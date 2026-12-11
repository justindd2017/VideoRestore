// Windows x64 OpenFX proof-of-concept. Requires official OFX SDK headers.
#include <ofxCore.h>
#include <ofxImageEffect.h>
#include <ofxProperty.h>
#include <ofxParam.h>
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

static OfxHost* host=nullptr;
static const OfxPropertySuiteV1* P=nullptr;
static const OfxImageEffectSuiteV1* E=nullptr;
static const OfxParameterSuiteV1* A=nullptr;
static void require(OfxStatus s){if(s!=kOfxStatOK)throw std::runtime_error("OFX call failed");}
struct HTTP { HINTERNET h=nullptr; explicit HTTP(HINTERNET v):h(v){if(!h)throw std::runtime_error("HTTP unavailable");} ~HTTP(){WinHttpCloseHandle(h);} HTTP(const HTTP&)=delete; };
struct Image {OfxPropertySetHandle h=nullptr; ~Image(){if(h)E->clipReleaseImage(h);} };
static std::wstring hex(const char* s){std::wstring r;const wchar_t* d=L"0123456789abcdef";for(const unsigned char* p=reinterpret_cast<const unsigned char*>(s);*p;++p){r+=d[*p>>4];r+=d[*p&15];}return r;}
static std::vector<float> process(const std::vector<float>& src,int w,int h,const char* prompt,const char* profile,double strength,int mask,bool temporal=false){
    HTTP session(WinHttpOpen(L"VideoRestore/1.1",WINHTTP_ACCESS_TYPE_NO_PROXY,WINHTTP_NO_PROXY_NAME,WINHTTP_NO_PROXY_BYPASS,0));
    WinHttpSetTimeouts(session.h,3000,3000,120000,120000);
    HTTP conn(WinHttpConnect(session.h,L"127.0.0.1",8765,0));
    HTTP req(WinHttpOpenRequest(conn.h,L"POST",temporal?L"/temporal":L"/frame",nullptr,WINHTTP_NO_REFERER,WINHTTP_DEFAULT_ACCEPT_TYPES,0));
    std::wstring prof;for(const char* p=profile;*p;p++){if(!((*p>='a'&&*p<='z')||(*p>='0'&&*p<='9')||*p=='-'||*p=='_'))throw std::runtime_error("bad profile");prof+=wchar_t(*p);}
    std::wstring headers=L"Content-Type: application/octet-stream\r\nX-Width: "+std::to_wstring(w)+L"\r\nX-Height: "+std::to_wstring(h)+L"\r\nX-Strength: "+std::to_wstring(strength)+L"\r\nX-Profile: "+prof+L"\r\nX-Prompt-Hex: "+hex(prompt)+L"\r\nX-Output: "+(mask?L"mask":L"image")+L"\r\n";
    DWORD bytes=static_cast<DWORD>(src.size()*sizeof(float));
    if(!WinHttpSendRequest(req.h,headers.c_str(),static_cast<DWORD>(headers.size()),const_cast<float*>(src.data()),bytes,bytes,0)||!WinHttpReceiveResponse(req.h,nullptr))throw std::runtime_error("Server unavailable");
    DWORD code=0,size=sizeof(code);if(!WinHttpQueryHeaders(req.h,WINHTTP_QUERY_STATUS_CODE|WINHTTP_QUERY_FLAG_NUMBER,WINHTTP_HEADER_NAME_BY_INDEX,&code,&size,WINHTTP_NO_HEADER_INDEX)||code!=200)throw std::runtime_error("Backend rejected frame; inspect server log or /plan");
    std::vector<float> dst(size_t(w)*h*4); bytes=static_cast<DWORD>(dst.size()*sizeof(float));DWORD pos=0;
    while(pos<bytes){DWORD got=0;if(!WinHttpReadData(req.h,reinterpret_cast<char*>(dst.data())+pos,bytes-pos,&got)||!got)throw std::runtime_error("Incomplete frame");pos+=got;}
    char extra;DWORD got=0;if(!WinHttpReadData(req.h,&extra,1,&got)||got)throw std::runtime_error("Unexpected extra frame data");return dst;
}
static void defineString(OfxParamSetHandle ps,const char* name,const char* label,const char* value,bool multiline=false){OfxPropertySetHandle p;require(A->paramDefine(ps,kOfxParamTypeString,name,&p));P->propSetString(p,kOfxPropLabel,0,label);P->propSetString(p,kOfxParamPropDefault,0,value);P->propSetInt(p,kOfxParamPropAnimates,0,0);if(multiline)P->propSetString(p,kOfxParamPropStringMode,0,kOfxParamStringIsMultiLine);}
static bool temporalEnabled(OfxImageEffectHandle effect){
    int supported=0;
    if(P->propGetInt(host->host,kOfxImageEffectPropTemporalClipAccess,0,&supported)!=kOfxStatOK||!supported)return false;
    OfxParamSetHandle ps;OfxParamHandle param;int enabled=0;
    require(E->getParamSet(effect,&ps));require(A->paramGetHandle(ps,"temporal",&param,nullptr));require(A->paramGetValue(param,&enabled));
    return enabled!=0;
}
static bool neighborsAvailable(OfxImageClipHandle clip,double time){
    OfxPropertySetHandle props;double range[2];
    if(E->clipGetPropertySet(clip,&props)!=kOfxStatOK||P->propGetDoubleN(props,kOfxImageEffectPropFrameRange,2,range)!=kOfxStatOK)return false;
    return std::isfinite(time)&&std::isfinite(range[0])&&std::isfinite(range[1])&&time-1>=range[0]&&time+1<=range[1];
}
static bool appendNeighbor(OfxImageClipHandle clip,double time,const int* bounds,std::vector<float>& data){
    Image im;if(E->clipGetImage(clip,time,nullptr,&im.h)!=kOfxStatOK||!im.h)return false;
    int b[4],stride;char *depth=nullptr,*comp=nullptr;void* ptr=nullptr;
    if(P->propGetIntN(im.h,kOfxImagePropBounds,4,b)!=kOfxStatOK||!std::equal(b,b+4,bounds)||
       P->propGetString(im.h,kOfxImageEffectPropPixelDepth,0,&depth)!=kOfxStatOK||!depth||std::strcmp(depth,kOfxBitDepthFloat)||
       P->propGetString(im.h,kOfxImageEffectPropComponents,0,&comp)!=kOfxStatOK||!comp||std::strcmp(comp,kOfxImageComponentRGBA)||
       P->propGetInt(im.h,kOfxImagePropRowBytes,0,&stride)!=kOfxStatOK||
       P->propGetPointer(im.h,kOfxImagePropData,0,&ptr)!=kOfxStatOK||!ptr)return false;
    int w=b[2]-b[0],h=b[3]-b[1];if(std::abs(int64_t(stride))<int64_t(w)*16)return false;
    size_t offset=data.size();data.resize(offset+size_t(w)*h*4);
    for(int y=0;y<h;y++)std::memcpy(data.data()+offset+size_t(y)*w*4,(char*)ptr+ptrdiff_t(y)*stride,size_t(w)*16);
    return true;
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
        return kOfxStatOK;
      }
      if(!std::strcmp(action,kOfxImageEffectActionGetFramesNeeded)){
        if(!temporalEnabled(effect))return kOfxStatReplyDefault;
        double t;require(P->propGetDouble(in,kOfxPropTime,0,&t));OfxImageClipHandle source;
        require(E->clipGetHandle(effect,"Source",&source,nullptr));
        if(!neighborsAvailable(source,t))return kOfxStatReplyDefault;
        double range[]={t-1,t+1};require(P->propSetDoubleN(outArgs,"OfxImageClipPropFrameRange_Source",2,range));
        return kOfxStatOK;
      }
      if(!std::strcmp(action,kOfxActionCreateInstance)||!std::strcmp(action,kOfxActionDestroyInstance)||!std::strcmp(action,kOfxActionUnload))return kOfxStatOK;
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
        bool temporal=false;std::vector<float> batch;
        char* field=nullptr;
        bool fullFrame=P->propGetString(in,kOfxImageEffectPropFieldToRender,0,&field)==kOfxStatOK && field && !std::strcmp(field,kOfxImageFieldNone);
        // At the clip boundary, with unsupported fielding, or if neighbors are unavailable, use original single-frame path.
        if(strength>0 && fullFrame && temporalEnabled(effect) && neighborsAvailable(source,t) && uint64_t(w)*h*16*3<=512ull*1024*1024){
            batch.reserve(packed.size()*3);
            if(appendNeighbor(source,t-1,sb,batch)){
                batch.insert(batch.end(),packed.begin(),packed.end());
                if(!E->abort(effect)&&appendNeighbor(source,t+1,sb,batch))temporal=true;
            }
        }
        if(E->abort(effect))return kOfxStatFailed;
        auto restored=process(temporal?batch:packed,w,h,promptCopy.c_str(),profileCopy.c_str(),strength,mask,temporal);
        if(E->abort(effect))return kOfxStatFailed;
        for(int y=window[1];y<window[3];y++)std::memcpy((char*)dp+ptrdiff_t(y-db[1])*dr+ptrdiff_t(window[0]-db[0])*16,restored.data()+(size_t(y-sb[1])*w+window[0]-sb[0])*4,size_t(window[2]-window[0])*16);
        return kOfxStatOK;
      }
      return kOfxStatReplyDefault;
    }catch(...){return kOfxStatFailed;}
}
static void setHost(OfxHost* h){host=h;}
static OfxPlugin plugin={kOfxImageEffectPluginApi,1,"org.localrestore.UniversalRestore",0,2,setHost,entry};
extern "C" __declspec(dllexport) int OfxGetNumberOfPlugins(){return 1;}
extern "C" __declspec(dllexport) OfxPlugin* OfxGetPlugin(int n){return n==0?&plugin:nullptr;}
