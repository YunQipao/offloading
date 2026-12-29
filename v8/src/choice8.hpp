#pragma once
#include "controller.hpp"
inline Config make8(const string& name){
    bool classic=name=="merge"||name=="off";
    bool zero=name=="none"||name=="merge"||name=="edf";
    bool protect=!zero&&name!="open";
    Config c{name,classic?0:2,zero?0:name=="greedy"?3:4,protect,true,true,protect?4:0};
    c.edf=name=="edf";
    c.trim=!(classic||name=="pace"||name=="switch"||name=="fast");
    c.limit=!c.trim||name=="full"?32:name=="four"?4:name=="sixteen"?16:8;
    c.single=name=="key";
    c.adaptive=c.trim && name!="four" && name!="eight" && name!="sixteen" && name!="full";
    return c;
}
