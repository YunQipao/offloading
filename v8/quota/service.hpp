#pragma once
// Placed after Net, before State, inside the private kernel copy.
constexpr i64 FRAME8 = 24*SECOND;
inline i64 credit8 = FRAME8;
struct Service8 {
    // One private copy per calendar, including speculative calendars.
    static constexpr int depth=128;
    array<int,depth> by{};
    i64 mc=0,busy=0,idle=0,stalls=0,last=0,calls=0;
    i64 left(i64 at)const{
        assert(at>=last && at/FRAME8<depth);
        return credit8-by[at/FRAME8];
    }
    i64 available(i64 t)const{
        return left(t)?t:(t/FRAME8+1)*FRAME8;
    }
    template<bool write>
    static i64 replay(const Service8& a,Service8* out,i64 at,i64 work){
        assert(work>0 && at>=a.last);
        // At most one chunk per visited frame. Splits never re-round the work.
        while(work){
            i64 f=at/FRAME8;
            i64 edge=(f+1)*FRAME8;
            i64 take=min(work,min(a.left(at),edge-at));
            assert(take>=0);
            if constexpr(write){
                out->by[f]+=int(take);
                assert(out->by[f]<=credit8);
            }
            at+=take;work-=take;
            if(work)at=edge;
        }
        return at;
    }
    i64 peek(i64 at,i64 work)const{return replay<false>(*this,nullptr,at,work);}
    i64 run(i64 at,i64 work,int cycles){
        auto end=replay<true>(*this,this,at,work);
        assert(end>=at+work);
        stalls+=end>at+work;idle+=end-at-work;
        busy+=work;mc+=cycles;calls++;last=end;
        return end;
    }
    i64 verify(int mhz,i64 cpu)const{
        i64 sum=0;
        for(i64 z:by){assert(0<=z && z<=credit8);sum+=z;}
        assert(last==cpu&&sum==busy);
        // Each individual service was rounded up once, to integer us.
        assert(sum*mhz>=mc*SECOND && sum*mhz-mc*SECOND<max(1LL,calls)*mhz);
        return mc;
    }
};

inline void check8(){
    i64 old=credit8;
    credit8=FRAME8/2;
    Service8 q;
    auto half=credit8;
    assert(q.peek(0,half)==half && !q.calls && !q.by[0]);
    assert(q.run(0,half,12000)==half);
    assert(q.available(half)==FRAME8);
    assert(q.run(half,25000,25)==FRAME8+25000);
    assert(q.run(2*FRAME8-1000,3000,3)==2*FRAME8+2000);
    assert(q.by[0]==half && q.by[1]==26000 && q.by[2]==2000);
    assert(q.verify(1000,2*FRAME8+2000)==12028);
    assert(q.stalls==1 && q.idle==half);
    Service8 b;
    assert(b.run(0,half*3+1000,36001)==3*FRAME8+1000);
    assert(b.verify(1000,3*FRAME8+1000)==36001);
    credit8=old;
}
