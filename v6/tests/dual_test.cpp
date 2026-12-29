#include "adaptive.hpp"
#include <random>
#include <iostream>
int main(){
    Dual d(100,"dual");
    d.finish(4);assert(!d.has(4));d.finish(4);assert(d.has(4));
    assert(d.refresh().empty()&&d.short_share==.75);
    d.finish(4);d.refresh();assert(d.short_share==.375&&d.locked==1&&d.total_written==1);
    Dual s(100,"slow");s.finish(1);auto keys=s.refresh();assert(keys.size()==1&&!s.has(1));
    s.put_slow(1);assert(s.has(1));s.put_slow(1);assert(s.total_written==1);
    std::mt19937 g(91822);
    for(auto mode:{"dual","fixed","slow","fast","lru","rank"}){
        Dual c(256,mode);
        for(int j=0;j<1200;j++){
            for(int i=0;i<100;i++){int k=g()%470;c.finish(k,k%11+1);}
            int sum=0;
            for(int k:c.refresh()){sum+=c.bytes(k); c.put_slow(k);}
            if(c.mode!="rank")assert(sum<=20);
            int size=0,locked=0;
            for(auto x:c.resident){size+=c.bytes(x.first);if(x.second.protected_now)locked+=c.bytes(x.first);}
            assert(c.used==size&&size<=256&&c.locked==locked&&c.short_share>=0&&c.short_share<=1);
        }
    }
    std::cout<<"7200 epochs OK\n";
}
