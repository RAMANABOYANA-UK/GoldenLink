"""Generate a synthetic-only TFLite demonstration. No recorded crash data."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).parent/'vendor'))
import numpy as np
import flatbuffers as fb
import tflite as t

# Peak g, duration ms, angular jerk deg/s^3, initial m/s, losses at 1 and 2s.
# Artificial assumptions for demonstrating the pipeline, NOT measured distributions.
centers=np.array([
 [5,180,190000,20,12,17],
 [7,30,1700000,1,0,0],
 [3,60,145000,16,0.7,0.8],
 [1.6,260,32000,7,1,0.5],
 [2.4,30,40000,0,0,0]],float)
rng=np.random.default_rng(42)
def data(n):
    labels=rng.integers(5,size=n)
    raw=centers[labels]*rng.lognormal(0,.34,(n,6))
    raw[:,3:]+=rng.normal(0,.45,(n,3))
    raw[:,3]=raw[:,3].clip(0)
    raw[:,4:]=np.minimum(raw[:,4:],raw[:,3,None])
    raw[:,2]=np.log10(1+raw[:,2])
    valid=rng.random((n,2))>.2
    raw[:,2]*=valid[:,0]
    raw[:,3:]*=valid[:,1,None]
    return np.column_stack((raw/[8,300,7,30,25,25],valid)),labels

x,y=data(5000)
weights=[rng.normal(0,.4,(8,20)),np.zeros(20),rng.normal(0,.4,(20,5)),np.zeros(5)]
def predict(x):
    w,b,v,c=weights
    h=np.maximum(0,x@w+b)
    z=h@v+c
    p=np.exp(z-z.max(axis=1,keepdims=True))
    return h,p/p.sum(axis=1,keepdims=True)

m=[0]*4
s=[0]*4
for step in range(1,2001):
    indices=rng.integers(len(x),size=96)
    batch=x[indices]
    h,p=predict(batch)
    dz=(p-np.eye(5)[y[indices]])/len(batch)
    dh=(dz@weights[2].T)*(h>0)
    for i,g in enumerate([batch.T@dh,dh.sum(0),h.T@dz,dz.sum(0)]):
        m[i]=.9*m[i]+.1*g
        s[i]=.999*s[i]+.001*g*g
        weights[i]-=.01*m[i]/(1-.9**step)/(np.sqrt(s[i]/(1-.999**step))+1e-8)
xt,yt=data(1000)
print('Synthetic-only agreement',np.mean(predict(xt)[1].argmax(1)==yt))

B=fb.Builder(8192)
def vec(items):
    B.StartVector(4,len(items),4)
    for item in reversed(items): B.PrependUOffsetTRelative(item)
    return B.EndVector()
def ints(items):
    return B.CreateNumpyVector(np.array(items,dtype=np.int32))
def buffer(a):
    if a is not None: offset=B.CreateByteVector(a.astype('<f4').tobytes())
    t.BufferStart(B)
    if a is not None: t.BufferAddData(B,offset)
    return t.BufferEnd(B)
w,b,v,c=weights
buffers=vec([buffer(a) for a in (None,w.T,b,v.T,c)])
def tensor(name,shape,index):
    n=B.CreateString(name)
    sh=ints(shape)
    t.TensorStart(B)
    t.TensorAddName(B,n)
    t.TensorAddType(B,t.TensorType.FLOAT32)
    t.TensorAddBuffer(B,index)
    t.TensorAddShape(B,sh)
    return t.TensorEnd(B)
tensors=vec([tensor(*spec) for spec in [
 ('features',[1,8],0),('w',[20,8],1),('b',[20],2),('hidden',[1,20],0),
 ('v',[5,20],3),('c',[5],4),('logits',[1,5],0),('scores',[1,5],0)]])
def code(op):
    t.OperatorCodeStart(B)
    t.OperatorCodeAddDeprecatedBuiltinCode(B,op)
    t.OperatorCodeAddBuiltinCode(B,op)
    t.OperatorCodeAddVersion(B,1)
    return t.OperatorCodeEnd(B)
codes=vec([code(t.BuiltinOperator.FULLY_CONNECTED),code(t.BuiltinOperator.SOFTMAX)])
def op(inputs,out,soft=False,relu=False):
    if soft:
        t.SoftmaxOptionsStart(B)
        t.SoftmaxOptionsAddBeta(B,1.)
        opts=t.SoftmaxOptionsEnd(B)
        typ=t.BuiltinOptions.SoftmaxOptions
    else:
        t.FullyConnectedOptionsStart(B)
        if relu: t.FullyConnectedOptionsAddFusedActivationFunction(B,t.ActivationFunctionType.RELU)
        opts=t.FullyConnectedOptionsEnd(B)
        typ=t.BuiltinOptions.FullyConnectedOptions
    ins,outs=ints(inputs),ints([out])
    t.OperatorStart(B)
    t.OperatorAddOpcodeIndex(B,int(soft))
    t.OperatorAddInputs(B,ins)
    t.OperatorAddOutputs(B,outs)
    t.OperatorAddBuiltinOptionsType(B,typ)
    t.OperatorAddBuiltinOptions(B,opts)
    return t.OperatorEnd(B)
ops=vec([op([0,1,2],3,relu=True),op([3,4,5],6),op([6],7,soft=True)])
ins,outs,name=ints([0]),ints([7]),B.CreateString('goldenlink_demo')
t.SubGraphStart(B)
t.SubGraphAddName(B,name)
t.SubGraphAddTensors(B,tensors)
t.SubGraphAddInputs(B,ins)
t.SubGraphAddOutputs(B,outs)
t.SubGraphAddOperators(B,ops)
graphs=vec([t.SubGraphEnd(B)])
desc=B.CreateString('Synthetic only. Not validated for emergency use.')
t.ModelStart(B)
t.ModelAddVersion(B,3)
t.ModelAddDescription(B,desc)
t.ModelAddOperatorCodes(B,codes)
t.ModelAddSubgraphs(B,graphs)
t.ModelAddBuffers(B,buffers)
B.Finish(t.ModelEnd(B),file_identifier=b'TFL3')
Path('assets/crash.tflite').write_bytes(B.Output())

