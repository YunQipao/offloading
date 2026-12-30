def accelerate(h):
    target='for(int v=0;v<cfg.n;v++){\n            if(live&&v==live->root[0].node)continue;'
    assert h.count(target)==1
    h=h.replace(target,'''for(int r=0;r<cfg.n;r++){
            int v=mode=="bound"?(d+r)%cfg.n:r;
            if(live&&v==live->root[0].node)continue;
            if(mode=="bound"&&opt==0){
                Time lower=now+cfg.work(b,v)+(v==d?0:output+cfg.prop+(input?input+cfg.prop:0));
                if(lower>best.end)continue;
            }''')
    return h.replace('x.ready=x.start+cfg.work(b,v);','''x.ready=x.start+cfg.work(b,v);
            if(mode=="bound"&&opt==0&&x.ready+(v==d?0:output+cfg.prop)>best.end)continue;''')
