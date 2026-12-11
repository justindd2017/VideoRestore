#include "field_policy.h"
#include <iostream>
#include <stdexcept>
using vr::Field;
static void check(bool ok,const char* label) {if(!ok)throw std::runtime_error(label);}
int main(){
    try{
        check(vr::classifyField(kOfxStatOK,kOfxImageFieldNone).value==Field::none,"none");
        check(vr::classifyField(kOfxStatOK,kOfxImageFieldBoth).value==Field::both,"both");
        check(vr::classifyField(kOfxStatOK,kOfxImageFieldUpper).value==Field::upper,"upper");
        check(vr::classifyField(kOfxStatOK,kOfxImageFieldLower).value==Field::lower,"lower");
        check(vr::classifyField(kOfxStatFailed,nullptr).value==Field::unavailable,"missing");
        check(vr::classifyField(kOfxStatOK,"other\r\n").raw=="other__","sanitize");
        auto ready=[](Field r,Field c,Field i){return std::string(vr::temporalFieldReason(r,c,i))=="ready";};
        check(ready(Field::none,Field::none,Field::none),"progressive");
        check(ready(Field::both,Field::none,Field::none),"both render progressive source");
        // Reproduce the exact Resolve diagnostic: Both, None, empty, all status OK.
        auto render=vr::classifyField(kOfxStatOK,kOfxImageFieldBoth);
        auto clip=vr::classifyField(kOfxStatOK,kOfxImageFieldNone);
        auto image=vr::classifyField(kOfxStatOK,"");
        check(image.value==Field::unavailable&&image.raw=="empty"&&image.status==kOfxStatOK,"empty metadata retained");
        check(ready(render.value,clip.value,image.value),"Resolve progressive clip with empty image field");
        check(vr::progressiveSource(clip.value,image.value),"empty neighbor field with progressive clip");
        check(!ready(render.value,Field::unavailable,image.value),"empty metadata alone is insufficient");
        check(!ready(render.value,Field::upper,image.value),"empty metadata cannot override interlaced clip");
        check(!ready(render.value,clip.value,vr::classifyField(kOfxStatOK,"UnrecognizedField").value),"unknown nonempty image field rejected");
        check(!ready(image.value,clip.value,Field::none),"empty render field still rejected");
        check(ready(Field::both,Field::none,Field::unavailable),"progressive clip");
        check(ready(Field::both,Field::unavailable,Field::none),"progressive image");
        check(!ready(Field::both,Field::upper,Field::both),"interlaced clip");
        check(!ready(Field::both,Field::none,Field::both),"interlaced image");
        check(!ready(Field::upper,Field::none,Field::none),"single field");
        check(!ready(Field::lower,Field::none,Field::none),"single field lower");
        check(!ready(Field::other,Field::none,Field::none),"unknown render");
        check(!ready(Field::both,Field::unavailable,Field::unavailable),"no proof");
        check(!ready(Field::none,Field::other,Field::none),"unknown clip");
        check(!vr::progressiveSource(Field::none,Field::lower),"interlaced neighbor");
        std::cout<<"OFX field policy tests passed\n";return 0;
    }catch(const std::exception& ex){std::cerr<<ex.what()<<"\n";return 1;}
}
