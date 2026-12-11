// Windows x64 OpenFX proof-of-concept. Requires official OFX SDK headers.
#include <ofxCore.h>
#include <ofxImageEffect.h>
#include <ofxProperty.h>
#include <ofxParam.h>
#include "field_policy.h"
#include <windows.h>
#include <winhttp.h>
#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <limits>
#include <cstdint>
#include <cstddef>
#include <initializer_list>
#include <cstring>
#include <stdexcept>
#include <string>
#include <vector>
#include <map>
#include <mutex>
#include <memory>

static OfxHost* host=nullptr;
static const OfxPropertySuiteV1* P=nullptr;
static const OfxImageEffectSuiteV1* E=nullptr;
static const OfxParameterSuiteV1* A=nullptr;
static void require(OfxStatus s){if(s!=kOfxStatOK)throw std::runtime_error("OFX call failed");}
struct HTTP { HINTERNET h=nullptr; explicit HTTP(HINTERNET v):h(v){if(!h)throw std::runtime_error("HTTP unavailable");} ~HTTP(){WinHttpCloseHandle(h);} HTTP(const HTTP&)=delete; };
struct Image {OfxPropertySetHandle h=nullptr; ~Image(){if(h)E->clipReleaseImage(h);} };
static std::wstring hex(const char* s){std::wstring r;const wchar_t* d=L"0123456789abcdef";for(const unsigned char* p=reinterpret_cast<const unsigned char*>(s);*p;++p){r+=d[*p>>4];r+=d[*p&15];}return r;}
static std::vector<float> process(const std::vector<float>& src,int w,int h,const char* prompt,const char* profile,double strength,int mask,bool temporal,const std::string& diagnostic,bool cuda,double sensitivity){
    HTTP session(WinHttpOpen(L"VideoRestore/1.1-rc5",WINHTTP_ACCESS_TYPE_NO_PROXY,WINHTTP_NO_PROXY_NAME,WINHTTP_NO_PROXY_BYPASS,0));
    WinHttpSetTimeouts(session.h,3000,3000,120000,120000);
    HTTP conn(WinHttpConnect(session.h,L"127.0.0.1",8765,0));
    HTTP req(WinHttpOpenRequest(conn.h,L"POST",temporal?L"/temporal":L"/frame",nullptr,WINHTTP_NO_REFERER,WINHTTP_DEFAULT_ACCEPT_TYPES,0));
    std::wstring prof;for(const char* p=profile;*p;p++){if(!((*p>='a'&&*p<='z')||(*p>='0'&&*p<='9')||*p=='-'||*p=='_'))throw std::runtime_error("bad profile");prof+=wchar_t(*p);}
    std::wstring headers=L"Content-Type: application/octet-stream\r\nX-Width: "+std::to_wstring(w)+L"\r\nX-Height: "+std::to_wstring(h)+L"\r\nX-Strength: "+std::to_wstring(strength)+L"\r\nX-Profile: "+prof+L"\r\nX-Prompt-Hex: "+hex(prompt)+L"\r\nX-Output: "+(mask?L"mask":L"image")+L"\r\n";
    headers+=L"X-VR-Diagnostic: "+std::wstring(diagnostic.begin(),diagnostic.end())+L"\r\n";
    headers+=cuda?L"X-Engine: cuda\r\n":L"X-Engine: cpu\r\n";
    headers+=L"X-Dust-Sensitivity: "+std::to_wstring(sensitivity)+L"\r\n";
    DWORD bytes=static_cast<DWORD>(src.size()*sizeof(float));
    if(!WinHttpSendRequest(req.h,headers.c_str(),static_cast<DWORD>(headers.size()),const_cast<float*>(src.data()),bytes,bytes,0)||!WinHttpReceiveResponse(req.h,nullptr))throw std::runtime_error("Server unavailable");
    DWORD code=0,size=sizeof(code);if(!WinHttpQueryHeaders(req.h,WINHTTP_QUERY_STATUS_CODE|WINHTTP_QUERY_FLAG_NUMBER,WINHTTP_HEADER_NAME_BY_INDEX,&code,&size,WINHTTP_NO_HEADER_INDEX)||code!=200)throw std::runtime_error("Backend rejected frame; inspect server log or /plan");
    std::vector<float> dst(size_t(w)*h*4); bytes=static_cast<DWORD>(dst.size()*sizeof(float));DWORD pos=0;
    while(pos<bytes){DWORD got=0;if(!WinHttpReadData(req.h,reinterpret_cast<char*>(dst.data())+pos,bytes-pos,&got)||!got)throw std::runtime_error("Incomplete frame");pos+=got;}
    char extra;DWORD got=0;if(!WinHttpReadData(req.h,&extra,1,&got)||got)throw std::runtime_error("Unexpected extra frame data");return dst;
}
static void defineString(OfxParamSetHandle ps,const char* name,const char* label,const char* value,bool multiline=false){OfxPropertySetHandle p;require(A->paramDefine(ps,kOfxParamTypeString,name,&p));P->propSetString(p,kOfxPropLabel,0,label);P->propSetString(p,kOfxParamPropDefault,0,value);P->propSetInt(p,kOfxParamPropAnimates,0,0);if(multiline)P->propSetString(p,kOfxParamPropStringMode,0,kOfxParamStringIsMultiLine);}
// All diagnostic values are locally generated ASCII tokens or numeric properties.
// Do not send prompts, paths or pixel contents in diagnostic headers.
struct InstanceDiagnostics {
    std::mutex mutex;
    std::map<double,std::string> framesNeeded;
};
static InstanceDiagnostics* diagnostics(OfxImageEffectHandle effect){
    OfxPropertySetHandle props;void* ptr=nullptr;
    if(E->getPropertySet(effect,&props)!=kOfxStatOK||P->propGetPointer(props,kOfxPropInstanceData,0,&ptr)!=kOfxStatOK)return nullptr;
    return static_cast<InstanceDiagnostics*>(ptr);
}
static void noteFramesNeeded(OfxImageEffectHandle effect,double t,const std::string& status){
    auto* d=diagnostics(effect);if(!d||!std::isfinite(t))return;
    std::lock_guard<std::mutex> lock(d->mutex);
    if(d->framesNeeded.size()>=128)d->framesNeeded.clear();
    d->framesNeeded[t]=status;
}
static std::string framesNeededStatus(OfxImageEffectHandle effect,double t){
    auto* d=diagnostics(effect);if(!d||!std::isfinite(t))return "not_observed";
    std::lock_guard<std::mutex> lock(d->mutex);
    auto it=d->framesNeeded.find(t);return it==d->framesNeeded.end()?"not_observed":it->second;
}
struct TemporalCapability {
    int hostValue=0,enabled=0; OfxStatus hostStatus=kOfxStatFailed,paramStatus=kOfxStatFailed;
};
static TemporalCapability temporalCapability(OfxImageEffectHandle effect){
    TemporalCapability c;
    c.hostStatus=P->propGetInt(host->host,kOfxImageEffectPropTemporalClipAccess,0,&c.hostValue);
    OfxParamSetHandle ps;OfxParamHandle param;
    c.paramStatus=E->getParamSet(effect,&ps);
    if(c.paramStatus==kOfxStatOK)c.paramStatus=A->paramGetHandle(ps,"temporal",&param,nullptr);
    if(c.paramStatus==kOfxStatOK)c.paramStatus=A->paramGetValue(param,&c.enabled);
    return c;
}
static std::string capabilityReason(const TemporalCapability& c){
    if(c.paramStatus!=kOfxStatOK)return "temporal_param_unavailable";
    if(!c.enabled)return "temporal_disabled";
    if(c.hostStatus!=kOfxStatOK)return "host_temporal_property_unavailable";
    if(!c.hostValue)return "host_temporal_unsupported";
    return "ready";
}
struct SourceRange {
    double lo=0,hi=0;OfxStatus status=kOfxStatFailed;
    bool valid()const{return status==kOfxStatOK&&std::isfinite(lo)&&std::isfinite(hi)&&lo<=hi;}
};
static SourceRange sourceRange(OfxImageClipHandle clip){
    SourceRange r;OfxPropertySetHandle props;double range[2]={0,0};
    r.status=E->clipGetPropertySet(clip,&props);
    if(r.status==kOfxStatOK)r.status=P->propGetDoubleN(props,kOfxImageEffectPropFrameRange,2,range);
    r.lo=range[0];r.hi=range[1];return r;
}
static std::string rangeReason(const SourceRange& r,double t){
    if(!r.valid()||!std::isfinite(t))return "source_range_unavailable";
    if(t-1<r.lo||t+1>r.hi)return "clip_boundary";
    return "ready";
}
static std::string boundsString(const int* b){
    return std::to_string(b[0])+","+std::to_string(b[1])+","+std::to_string(b[2])+","+std::to_string(b[3]);
}
static vr::FieldInfo readField(OfxPropertySetHandle props,const char* key){
    char* value=nullptr;
    if(!props)return vr::classifyField(kOfxStatFailed,nullptr);
    auto status=P->propGetString(props,key,0,&value);
    return vr::classifyField(status,value);
}
static std::string appendNeighbor(OfxImageClipHandle clip,double time,const int* bounds,std::vector<float>& data,vr::Field clipField){

    Image im;auto status=E->clipGetImage(clip,time,nullptr,&im.h);
    if(status!=kOfxStatOK)return "clipGetImage_status_"+std::to_string(status);
    if(!im.h)return "null_image";
    auto field=readField(im.h,kOfxImagePropField);
    if(!vr::progressiveSource(clipField,field.value))return "neighbor_field_"+field.raw;
    int b[4],stride;char *depth=nullptr,*comp=nullptr;void* ptr=nullptr;
    if(P->propGetIntN(im.h,kOfxImagePropBounds,4,b)!=kOfxStatOK)return "bounds_unavailable";
    if(!std::equal(b,b+4,bounds))return "bounds_mismatch_"+boundsString(b);
    if(P->propGetString(im.h,kOfxImageEffectPropPixelDepth,0,&depth)!=kOfxStatOK||!depth||std::strcmp(depth,kOfxBitDepthFloat))return "depth_not_float";
    if(P->propGetString(im.h,kOfxImageEffectPropComponents,0,&comp)!=kOfxStatOK||!comp||std::strcmp(comp,kOfxImageComponentRGBA))return "components_not_rgba";
    if(P->propGetInt(im.h,kOfxImagePropRowBytes,0,&stride)!=kOfxStatOK)return "row_bytes_unavailable";
    if(P->propGetPointer(im.h,kOfxImagePropData,0,&ptr)!=kOfxStatOK||!ptr)return "data_unavailable";
    int w=b[2]-b[0],h=b[3]-b[1];if(std::abs(int64_t(stride))<int64_t(w)*16)return "row_bytes_invalid";
    size_t offset=data.size();data.resize(offset+size_t(w)*h*4);
    for(int y=0;y<h;y++)std::memcpy(data.data()+offset+size_t(y)*w*4,(char*)ptr+ptrdiff_t(y)*stride,size_t(w)*16);
    return "ok";
}
static OfxStatus entry(const char* action,const void* handle,OfxPropertySetHandle in,OfxPropertySetHandle outArgs){
    try {
      auto effect=(OfxImageEffectHandle)handle;
      if(!std::strcmp(action,kOfxActionLoad)){
        P=(const OfxPropertySuiteV1*)host->fetchSuite(host->host,kOfxPropertySuite,1);E=(const OfxImageEffectSuiteV1*)host->fetchSuite(host->host,kOfxImageEffectSuite,1);A=(const OfxParameterSuiteV1*)host->fetchSuite(host->host,kOfxParameterSuite,1);return P&&E&&A?kOfxStatOK:kOfxStatErrMissingHostFeature;
      }
      if(!std::strcmp(action,kOfxActionDescribe)){
        OfxPropertySetHandle p;require(E->getPropertySet(effect,&p));P->propSetString(p,kOfxPropLabel,0,"VideoRestore (development)");P->propSetString(p,kOfxImageEffectPluginPropGrouping,0,"Local AI Restoration");P->propSetString(p,kOfxImageEffectPropSupportedContexts,0,kOfxImageEffectContextFilter);P->propSetString(p,kOfxImageEffectPropSupportedPixelDepths,0,kOfxBitDepthFloat);P->propSetInt(p,kOfxImageEffectPropSupportsTiles,0,0);P->propSetInt(p,kOfxImageEffectPropSupportsMultiResolution,0,0);P->propSetInt(p,kOfxImageEffectPropTemporalClipAccess,0,1);P->propSetString(p,kOfxImageEffectPluginRenderThreadSafety,0,kOfxImageEffectRenderUnsafe);P->propSetInt(p,kOfxImageEffectPluginPropHostFrameThreading,0,0);return kOfxStatOK;
      }
      if(!std::strcmp(action,kOfxImageEffectActionDescribeInContext)){
        for(const char* name:{"Source","Output"}){OfxPropertySetHandle p;require(E->clipDefine(effect,name,&p));P->propSetString(p,kOfxImageEffectPropSupportedComponents,0,kOfxImageComponentRGBA);P->propSetInt(p,kOfxImageEffectPropSupportsTiles,0,0);if(!std::strcmp(name,"Source"))P->propSetInt(p,kOfxImageEffectPropTemporalClipAccess,0,1);}
        OfxParamSetHandle ps;require(E->getParamSet(effect,&ps));defineString(ps,"prompt","Restoration prompt","Remove dust",true);defineString(ps,"profile","Source profile","super8");
        OfxPropertySetHandle p;require(A->paramDefine(ps,kOfxParamTypeDouble,"strength",&p));P->propSetDouble(p,kOfxParamPropDefault,0,.5);P->propSetDouble(p,kOfxParamPropMin,0,0);P->propSetDouble(p,kOfxParamPropMax,0,1);P->propSetDouble(p,kOfxParamPropDisplayMin,0,0);P->propSetDouble(p,kOfxParamPropDisplayMax,0,1);
        require(A->paramDefine(ps,kOfxParamTypeBoolean,"mask",&p));P->propSetString(p,kOfxPropLabel,0,"Dust mask output");P->propSetInt(p,kOfxParamPropDefault,0,0);
        require(A->paramDefine(ps,kOfxParamTypeBoolean,"temporal",&p));P->propSetString(p,kOfxPropLabel,0,"Use adjacent frames for dust (experimental)");P->propSetInt(p,kOfxParamPropDefault,0,0);P->propSetInt(p,kOfxParamPropAnimates,0,0);
        require(A->paramDefine(ps,kOfxParamTypeBoolean,"cuda",&p));P->propSetString(p,kOfxPropLabel,0,"Use CUDA acceleration (experimental)");P->propSetInt(p,kOfxParamPropDefault,0,0);P->propSetInt(p,kOfxParamPropAnimates,0,0);
        require(A->paramDefine(ps,kOfxParamTypeDouble,"dust_sensitivity",&p));P->propSetString(p,kOfxPropLabel,0,"Temporal dust sensitivity");P->propSetDouble(p,kOfxParamPropDefault,0,.5);P->propSetDouble(p,kOfxParamPropMin,0,0);P->propSetDouble(p,kOfxParamPropMax,0,1);P->propSetDouble(p,kOfxParamPropDisplayMin,0,0);P->propSetDouble(p,kOfxParamPropDisplayMax,0,1);
        return kOfxStatOK;
      }
      if(!std::strcmp(action,kOfxImageEffectActionGetFramesNeeded)){
        double t;require(P->propGetDouble(in,kOfxPropTime,0,&t));
        auto reason=capabilityReason(temporalCapability(effect));
        if(reason!="ready"){noteFramesNeeded(effect,t,reason);return kOfxStatReplyDefault;}
        OfxImageClipHandle source;require(E->clipGetHandle(effect,"Source",&source,nullptr));
        reason=rangeReason(sourceRange(source),t);
        if(reason!="ready"){noteFramesNeeded(effect,t,reason);return kOfxStatReplyDefault;}
        double range[]={t-1,t+1};
        auto status=P->propSetDoubleN(outArgs,"OfxImageClipPropFrameRange_Source",2,range);
        noteFramesNeeded(effect,t,status==kOfxStatOK?"requested":"request_status_"+std::to_string(status));
        require(status);return kOfxStatOK;
      }
      if(!std::strcmp(action,kOfxActionCreateInstance)){
        OfxPropertySetHandle props;require(E->getPropertySet(effect,&props));
        auto data=std::make_unique<InstanceDiagnostics>();
        require(P->propSetPointer(props,kOfxPropInstanceData,0,data.get()));data.release();return kOfxStatOK;
      }
      if(!std::strcmp(action,kOfxActionDestroyInstance)){
        auto* data=diagnostics(effect);OfxPropertySetHandle props;
        if(E->getPropertySet(effect,&props)==kOfxStatOK)P->propSetPointer(props,kOfxPropInstanceData,0,nullptr);
        delete data;return kOfxStatOK;
      }
      if(!std::strcmp(action,kOfxActionUnload))return kOfxStatOK;
      if(!std::strcmp(action,kOfxImageEffectActionRender)){
        double t;require(P->propGetDouble(in,kOfxPropTime,0,&t));int window[4];require(P->propGetIntN(in,kOfxImageEffectPropRenderWindow,4,window));
        OfxImageClipHandle source,output;require(E->clipGetHandle(effect,"Source",&source,nullptr));require(E->clipGetHandle(effect,"Output",&output,nullptr));Image src,dst;require(E->clipGetImage(source,t,nullptr,&src.h));require(E->clipGetImage(output,t,nullptr,&dst.h));
        int sb[4],db[4],sr,dr;void *sp=nullptr,*dp=nullptr;char *depth=nullptr,*comp=nullptr;
        for(auto im:{src.h,dst.h}){require(P->propGetString(im,kOfxImageEffectPropPixelDepth,0,&depth));if(std::strcmp(depth,kOfxBitDepthFloat))return kOfxStatErrImageFormat;require(P->propGetString(im,kOfxImageEffectPropComponents,0,&comp));if(std::strcmp(comp,kOfxImageComponentRGBA))return kOfxStatErrImageFormat;}
        require(P->propGetIntN(src.h,kOfxImagePropBounds,4,sb));require(P->propGetIntN(dst.h,kOfxImagePropBounds,4,db));require(P->propGetInt(src.h,kOfxImagePropRowBytes,0,&sr));require(P->propGetInt(dst.h,kOfxImagePropRowBytes,0,&dr));require(P->propGetPointer(src.h,kOfxImagePropData,0,&sp));require(P->propGetPointer(dst.h,kOfxImagePropData,0,&dp));
        if(!sp||!dp)return kOfxStatFailed;int w=sb[2]-sb[0],h=sb[3]-sb[1];if(w<=0||h<=0||uint64_t(w)*h*16>256ull*1024*1024)return kOfxStatErrMemory;
        if(std::abs(int64_t(sr))<int64_t(w)*16||std::abs(int64_t(dr))<int64_t(db[2]-db[0])*16)return kOfxStatErrImageFormat;
        if(window[0]<std::max(sb[0],db[0])||window[1]<std::max(sb[1],db[1])||window[2]>std::min(sb[2],db[2])||window[3]>std::min(sb[3],db[3]))return kOfxStatErrImageFormat;
        std::vector<float> packed(size_t(w)*h*4);for(int y=0;y<h;y++)std::memcpy(packed.data()+size_t(y)*w*4,(char*)sp+ptrdiff_t(y)*sr,size_t(w)*16);
        OfxParamSetHandle ps;require(E->getParamSet(effect,&ps));OfxParamHandle ph;char *prompt=nullptr,*profile=nullptr;double strength;int mask;
        require(A->paramGetHandle(ps,"prompt",&ph,nullptr));require(A->paramGetValue(ph,&prompt));std::string promptCopy=prompt?prompt:"";
        require(A->paramGetHandle(ps,"profile",&ph,nullptr));require(A->paramGetValue(ph,&profile));std::string profileCopy=profile?profile:"";
        require(A->paramGetHandle(ps,"strength",&ph,nullptr));require(A->paramGetValueAtTime(ph,t,&strength));require(A->paramGetHandle(ps,"mask",&ph,nullptr));require(A->paramGetValueAtTime(ph,t,&mask));
        if(E->abort(effect))return kOfxStatFailed;
        int cuda=0;if(A->paramGetHandle(ps,"cuda",&ph,nullptr)==kOfxStatOK)A->paramGetValue(ph,&cuda);
        double sensitivity=.5;if(A->paramGetHandle(ps,"dust_sensitivity",&ph,nullptr)==kOfxStatOK)A->paramGetValueAtTime(ph,t,&sensitivity);
        bool temporal=false;std::vector<float> batch;
        auto renderField=readField(in,kOfxImageEffectPropFieldToRender);
        OfxPropertySetHandle clipProps=nullptr;
        E->clipGetPropertySet(source,&clipProps);
        auto clipField=readField(clipProps,kOfxImageClipPropFieldOrder);
        auto imageField=readField(src.h,kOfxImagePropField);
        std::string fieldReason=vr::temporalFieldReason(renderField.value,clipField.value,imageField.value);
        auto capability=temporalCapability(effect);auto range=sourceRange(source);
        std::string reason=capabilityReason(capability),prev="not_attempted",next="not_attempted";
        if(reason=="ready"){
            if(strength<=0)reason="zero_strength";
            else if(fieldReason!="ready")reason=fieldReason;
            else if(std::min(w,h)<8)reason="frame_too_small";
            else if(uint64_t(w)*h*16*3>512ull*1024*1024)reason="transport_budget";
            else reason=rangeReason(range,t);
        }
        if(reason=="ready"){
            batch.reserve(packed.size()*3);
            prev=appendNeighbor(source,t-1,sb,batch,clipField.value);
            if(prev!="ok")reason="previous_frame_failed";
            else {
                batch.insert(batch.end(),packed.begin(),packed.end());
                if(!E->abort(effect)){
                    next=appendNeighbor(source,t+1,sb,batch,clipField.value);
                    if(next=="ok"){temporal=true;reason="temporal_active";}
                    else reason="next_frame_failed";
                }
            }
        }
        if(E->abort(effect))return kOfxStatFailed;
        std::string trace="version=rc5 reason="+reason+
            " enabled="+std::to_string(capability.enabled)+" param_status="+std::to_string(capability.paramStatus)+
            " host_temporal="+std::to_string(capability.hostValue)+" host_status="+std::to_string(capability.hostStatus)+
            " field="+std::string(vr::fieldName(renderField.value))+" field_raw="+renderField.raw+" field_status="+std::to_string(renderField.status)+
            " clip_field="+clipField.raw+" clip_field_status="+std::to_string(clipField.status)+
            " image_field="+imageField.raw+" image_field_status="+std::to_string(imageField.status)+
            " cuda_requested="+std::to_string(cuda)+
            " time="+std::to_string(t)+" requested="+std::to_string(t-1)+","+std::to_string(t+1)+
            " source_range="+(range.valid()?std::to_string(range.lo)+","+std::to_string(range.hi):"unavailable")+
            " range_status="+std::to_string(range.status)+" frames_needed="+framesNeededStatus(effect,t)+
            " bounds="+boundsString(sb)+" previous="+prev+" next="+next+
            " strength="+std::to_string(strength);
        auto restored=process(temporal?batch:packed,w,h,promptCopy.c_str(),profileCopy.c_str(),strength,mask,temporal,trace,cuda!=0,sensitivity);
        if(E->abort(effect))return kOfxStatFailed;
        for(int y=window[1];y<window[3];y++)std::memcpy((char*)dp+ptrdiff_t(y-db[1])*dr+ptrdiff_t(window[0]-db[0])*16,restored.data()+(size_t(y-sb[1])*w+window[0]-sb[0])*4,size_t(window[2]-window[0])*16);
        return kOfxStatOK;
      }
      return kOfxStatReplyDefault;
    }catch(...){return kOfxStatFailed;}
}
static void setHost(OfxHost* h){host=h;}
static OfxPlugin plugin={kOfxImageEffectPluginApi,1,"org.localrestore.UniversalRestore",0,6,setHost,entry};
extern "C" __declspec(dllexport) int OfxGetNumberOfPlugins(){return 1;}
extern "C" __declspec(dllexport) OfxPlugin* OfxGetPlugin(int n){return n==0?&plugin:nullptr;}
