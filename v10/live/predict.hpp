// Estimates use only completed PACK observations within the current stream.
// Times are in microseconds. The priors and caps are fixed before running.
struct Forecast {
    double by_load[3]={1.,1.,1.}, pooled=1, station[N]{};
    int seen[3]{}, executing=0;
    long long n=0,sum=0,abs_err=0,base_err=0,abs_fixed=0;
    int mode=0;
    static int band(int k){return k<4?0:k<8?1:2;}
    double factor(int v,int active)const{
        if(mode==0)return 1;
        if(mode==1)return 1.7;
        if(mode==3)return pooled;
        int i=band(active);
        double w=double(seen[i])/(seen[i]+10.);
        return clamp(w*by_load[i]+(1-w)*pooled+station[v],.85,2.8);
    }
    void complete(int v,int k,int load,T predicted,T duration){
        int i=band(load);
        n++;sum+=duration;
        abs_err+=llabs(duration-predicted);
        base_err+=llabs(duration-cost[k]);
        abs_fixed+=llabs(duration-17*cost[k]/10);
        double ratio=clamp(double(duration)/cost[k],.75,3.);
        station[v]=clamp(.93*station[v]+.07*(ratio-pooled),-.3,.3);
        by_load[i]+=.10*(ratio-by_load[i]);seen[i]++;
        pooled+=.04*(ratio-pooled);--executing;
        assert(executing>=0);
    }
};
