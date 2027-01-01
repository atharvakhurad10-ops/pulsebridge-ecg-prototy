"""Rebuild the synthetic artifact model with Python and NumPy. No user records."""
import json
import numpy as np

LABELS=['clean','noise','flat','clip','drift','hum']


def dataset(seed, count, shift=False):
    rng=np.random.default_rng(seed)
    X=[]
    y=[]
    t=np.arange(1500)/500
    for c,label in enumerate(LABELS):
        for _ in range(count):
            period=rng.uniform(.56,1.2)
            p=(t/period+rng.random())%1
            def g(mu,width):
                return np.exp(-((p-mu)/width)**2)
            if shift:
                wave=37*g(.10,.044)-48*g(.245,.022)+270*g(.28,.020)-67*g(.33,.025)+92*g(.61,.076)
            else:
                wave=rng.uniform(25,50)*g(.14,.035)-60*g(.27,.014)+310*g(.30,rng.uniform(.008,.022))-92*g(.33,.019)+rng.uniform(58,98)*g(.58,.065)
            wave*=rng.uniform(.68,1.25)
            wave+=rng.normal(0,rng.uniform(.1,2),len(t))
            if label=='noise':wave+=rng.normal(0,rng.uniform(13,61),len(t))
            if label=='flat':wave=rng.normal(0,rng.uniform(0,2),len(t))
            if label=='clip':wave=np.minimum(wave,rng.uniform(55,132))
            if label=='drift':wave+=rng.uniform(45,140)*np.sin(2*np.pi*t*rng.uniform(.23,.72)+rng.random()*6)
            if label=='hum':wave+=rng.uniform(12,64)*np.sin(2*np.pi*t*rng.choice([50,60])+rng.random()*6)
            w=wave.round()
            d=np.diff(w)
            X.append([np.ptp(w),np.std(w),np.abs(d).mean(),np.std(d),
                      (w>=w.max()-1).mean(),np.std(w.reshape(15,100).mean(1)),
                      np.abs(w[50:]-w[:-50]).mean(),np.abs(np.diff(d)).mean()])
            y.append(c)
    return np.array(X),np.array(y)


def fit():
    x,y=dataset(517,400)
    mean=x.mean(0)
    std=x.std(0)
    x=(x-mean)/std
    rng=np.random.default_rng(42)
    params=[rng.normal(0,.32,(8,18)),np.zeros(18),rng.normal(0,.25,(18,10)),
            np.zeros(10),rng.normal(0,.3,(10,6)),np.zeros(6)]
    first=[0]*6
    second=[0]*6
    step=0
    def forward(x):
        a=np.tanh(x@params[0]+params[1])
        b=np.tanh(a@params[2]+params[3])
        z=b@params[4]+params[5]
        e=np.exp(z-z.max(1,keepdims=True))
        return a,b,e/e.sum(1,keepdims=True)
    for _ in range(40):
        for idx in np.array_split(rng.permutation(len(y)),24):
            step+=1
            a,b,out=forward(x[idx])
            dz=(out-np.eye(6)[y[idx]])/len(idx)
            db=(dz@params[4].T)*(1-b*b)
            da=(db@params[2].T)*(1-a*a)
            grads=[x[idx].T@da,da.sum(0),a.T@db,db.sum(0),b.T@dz,dz.sum(0)]
            for i,g in enumerate(grads):
                first[i]=.9*first[i]+.1*g
                second[i]=.999*second[i]+.001*g*g
                params[i]-=.006*(first[i]/(1-.9**step))/(np.sqrt(second[i]/(1-.999**step))+1e-8)
    model=dict(labels=LABELS,mean=mean.tolist(),std=std.tolist(),layers=[p.round(7).tolist() for p in params])
    for i,p in enumerate(params):params[i]=p.round(7)
    for name,seed,shift in [('held',1893,False),('shift',1027,True)]:
        v,t=dataset(seed,100,shift)
        _,_,probs=forward((v-mean)/std)
        pred=np.where(probs.max(1)<.8,6,probs.argmax(1))
        matrix=np.zeros((6,7),dtype=int)
        np.add.at(matrix,(t,pred),1)
        model[name]=matrix.tolist()
    return model


if __name__=='__main__':
    print(json.dumps(fit(),separators=(',',':')))
