struct Flags {
    bool own=false,share=true,dup=true,group=true,he=false,zhu=false,ama=false;
    string option;
    map<pair<int,int>,int> placement;
    void init(const string& label,const string& name,bool& cache,bool& gate,bool& slow){
        auto pos=label.find('_');
        option=pos==string::npos?"":label.substr(pos+1);
        he=name=="hecache";zhu=name=="zhucache";ama=name=="amadeo";
        own=(he||zhu||ama)&&option!="all";
        if(own){
            gate=option=="adm"||option=="reuse"||(option=="dup"||option=="fallback");
            share=!he||option=="reuse"||(option=="dup"||option=="fallback")||option=="onlyreuse"||option=="onlydup";
            dup=(option=="dup"||option=="fallback")||option=="onlydup";
            slow=he;
        }else if(name=="heft"||name=="edfeft"){
            cache=gate=share=dup=slow=false;
        }else{
            gate=option!="nogate";
            share=option!="nomerge";
            dup=share&&option!="nocopy";
            group=option!="nogroup";
        }
    }
};
inline Flags F;
