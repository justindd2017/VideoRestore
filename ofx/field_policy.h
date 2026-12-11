#pragma once
#include <ofxCore.h>
#include <ofxImageEffect.h>
#include <string>
#include <cstring>

namespace vr {
// Always use the SDK's actual values (OfxFieldBoth, not OfxImageFieldBoth).
enum class Field { none, both, upper, lower, unavailable, other };
struct FieldInfo {
    Field value=Field::unavailable;
    std::string raw="unavailable";
    OfxStatus status=kOfxStatFailed;
};
inline FieldInfo classifyField(OfxStatus status,const char* raw) {
    FieldInfo f; f.status=status;
    if(status!=kOfxStatOK||!raw)return f;
    // Resolve may return success with an empty image-level field property.
    // Empty means missing metadata, not an explicit field order. Preserve the
    // raw diagnostic while allowing affirmative progressive clip metadata.
    if(!*raw){f.raw="empty";return f;}
    if(!std::strcmp(raw,kOfxImageFieldNone))f.value=Field::none;
    else if(!std::strcmp(raw,kOfxImageFieldBoth))f.value=Field::both;
    else if(!std::strcmp(raw,kOfxImageFieldUpper))f.value=Field::upper;
    else if(!std::strcmp(raw,kOfxImageFieldLower))f.value=Field::lower;
    else f.value=Field::other;
    f.raw.clear();
    for(size_t i=0;i<80&&raw[i];++i) {
        unsigned char c=static_cast<unsigned char>(raw[i]);
        f.raw+=((c>='a'&&c<='z')||(c>='A'&&c<='Z')||(c>='0'&&c<='9')||c=='_'||c=='-'||c=='.')?static_cast<char>(c):'_';
    }
    if(f.raw.empty())f.raw="empty";
    return f;
}
inline const char* fieldName(Field f) {
    switch(f){
        case Field::none:return "none";
        case Field::both:return "both";
        case Field::upper:return "upper";
        case Field::lower:return "lower";
        case Field::unavailable:return "unavailable";
        default:return "other";
    }
}
// Both describes a render request, not proof of progressive source pixels.
// Accept it only if the clip or actual image explicitly identifies progressive
// content and neither reports interlaced/unknown content.
inline bool progressiveSource(Field clip,Field image) {
    auto compatible=[](Field f){return f==Field::none||f==Field::unavailable;};
    return compatible(clip)&&compatible(image)&&(clip==Field::none||image==Field::none);
}
inline const char* temporalFieldReason(Field render,Field clip,Field image) {
    if(render==Field::unavailable)return "field_property_unavailable";
    if(render==Field::upper||render==Field::lower)return "field_not_progressive";
    if(render==Field::other)return "field_unknown";
    if(!progressiveSource(clip,image))return "source_progressive_unconfirmed";
    return "ready";
}
}
