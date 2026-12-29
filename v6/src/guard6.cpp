#include "guard6.inc"
int main(int argc,char**argv){
    assert(argc==3);
    int seed=stoi(argv[1]);string dir=argv[2];
    for(int bw:{5,10,25})for(string e:{"g_burst","g_dense","g_stream","g_batch"})
        g5::run_input(seed,dir,e,bw);
    g5::dilemma(seed,dir,true);
    g5::dilemma(seed,dir,false);
}
