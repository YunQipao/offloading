#pragma once
#include "demand.hpp"

// Frame-level surrogate for an application-weighted service cost plus He Eq. (2).
// A single copy can save remote computation across the cluster. Further copies
// only save the last transfer. Compute exact changes before accepting a site.
struct Placement {
    int nodes;
    vector<uint16_t> mask;
    vector<int> active;
    vector<double> memory;
    vector<int> history;
    struct Option { int k; double net; bool existing; };
    explicit Placement(int n,int keys):nodes(n),mask(keys),memory(keys){}
    void observe(const vector<int>& count,const vector<int>& seen,const vector<int>& cls,
                 const array<double,5>&den) {
        vector<int> all;
        for(int k:history){
            memory[k]*=.5;
            if(memory[k]>=1.e-8 || mask[k] || count[k])all.push_back(k);
            else memory[k]=0;
        }
        for(int k:seen){
            assert(den[cls[k]]>0);
            if(!memory[k])all.push_back(k);
            memory[k]+=.5*count[k]/den[cls[k]];
        }
        history.swap(all);
    }
    // benefit(k,v,false) is the value of a sole copy. benefit(k,v,true)
    // is a local delivery saving when some other station retains a copy.
    template<class Benefit>
    int update(const vector<int>&kb,const array<int,10>&cap,Benefit benefit,
               double eta,double fraction, int offset){
        int accepted=0;
        vector<Option> opt;
        vector<int> keep;
        for(int j=0;j<nodes;j++){
            int v=(offset+j)%nodes; const int bit=1<<v;
            const i64 limit=floor(fraction*cap[v]);
            double before=0,after=0;
            opt.clear();keep.clear();
            for(int k:history){
                const int m=mask[k];const bool old=m&bit;
                double val=benefit(k,v,(m&~bit)!=0);
                if(old) before+=val;
                double net=val-(old?0.:eta*kb[k]/cap[v]);
                if(net>0) opt.push_back({k,net,old});
                // A resident with zero marginal benefit cannot displace a better object.
            }
            sort(opt.begin(),opt.end(),[&](const Option&x,const Option&y){
                const double a=x.net*kb[y.k], b=y.net*kb[x.k];
                if(a!=b)return a>b;
                return x.existing!=y.existing?x.existing>y.existing:x.k<y.k;
            });
            i64 used=0,changed=0;
            for(auto &o:opt){
                const int size=kb[o.k];
                if(used+size>cap[v]||(!o.existing&&changed+size>limit))continue;
                used+=size;
                if(!o.existing)changed+=size;
                keep.push_back(o.k);after+=o.net;
            }
            // Validate the integral solution of the single-site subproblem.
            if(after>before+1.e-12){
                for(int k:history)mask[k]&=~bit;
                for(int k:keep)mask[k]|=bit;
                assert(changed<=limit&&used<=cap[v]);
                accepted++;
            }
        }
        return accepted;
    }
};
