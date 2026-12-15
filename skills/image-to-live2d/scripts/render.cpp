// Headless preview for models through MOC 5.0. All motion and mesh evaluation uses Cubism.
#include "cubism_io.hpp"
#include "Physics/CubismPhysics.hpp"
#include "Physics/CubismPhysicsJson.hpp"
#include <array>
#include <cstdio>
#ifdef _WIN32
#include <io.h>
#include <fcntl.h>
#else
#include <unistd.h>
#endif
#include <numeric>

namespace Core = Live2D::Cubism::Core;
using Point = Core::csmVector2;
using Pixel = std::array<float, 4>;

// Core 5.3 renamed this function. SDKs before 5.3 have no csmBlendMode.hpp.
static const int* renderOrders(Core::csmModel* model) {
#if !__has_include("Rendering/csmBlendMode.hpp")
    return Core::csmGetDrawableRenderOrders(model);
#else
    return Core::csmGetRenderOrders(model);
#endif
}

struct Texture {
    int w, h;
    std::vector<Pixel> pixels;

    Texture(int width, int height, const std::string& file) : w(width), h(height) {
        auto data = readAsset(fs::current_path(), file);
        if (w <= 0 || h <= 0 || data.size() != size_t(w)*h*4) throw Error("invalid texture size");
        pixels.resize(data.size()/4);
        for (size_t i = 0; i < pixels.size(); ++i) {
            float a = data[4*i+3]/255.f;
            pixels[i] = {data[4*i]*a/255, data[4*i+1]*a/255, data[4*i+2]*a/255, a};
        }
    }

    Pixel sample(float u, float v) const {
        float x = std::clamp(u*w - .5f, 0.f, float(w-1));
        float y = std::clamp((1-v)*h - .5f, 0.f, float(h-1));
        int a = int(x), b = int(y)*w, c = std::min(a+1,w-1), d = std::min(b+w,(h-1)*w);
        x -= a; y -= int(y);
        Pixel out;
        for (int j=0; j<4; ++j)
            out[j] = (pixels[b+a][j]*(1-x) + pixels[b+c][j]*x)*(1-y)
                   + (pixels[d+a][j]*(1-x) + pixels[d+c][j]*x)*y;
        return out;
    }
};

struct Preview {
    CubismModel& m;
    int side;
    float scale, cx, cy;
    std::vector<Texture> textures;
    std::vector<unsigned char> rgb;
    std::vector<float> mask;
    std::vector<float> alpha;
    std::ofstream coverage;
    std::vector<int> order;
    std::vector<bool> selected;
    std::ofstream layers;

    Preview(CubismModel& model, int size) : m(model), side(size), rgb(size*size*3),
                                          mask(size*size), order(m.GetDrawableCount()) {
        std::ifstream list("textures");
        int w, h;
        while (list >> w >> h)
            textures.emplace_back(w,h,std::to_string(textures.size())+".rgba");
        if (textures.empty() || order.empty()) throw Error("no textures or drawables");
        std::ifstream include("only");
        if (include) {
            selected.assign(order.size(),false);
            std::string id;
            while (std::getline(include,id)) {
                int i=0;
                while (i<m.GetDrawableCount() && id!=m.GetDrawableId(i)->GetString().GetRawString()) ++i;
                if (i==m.GetDrawableCount()) throw Error("unknown drawable " + id);
                selected[i]=true;
            }
        }
        if (fs::exists("layers")) layers.open("layers");
        if (fs::exists("coverage.gray")) {
            if (side%2) throw Error("coverage requires 2x supersampling");
            coverage.exceptions(std::ios::failbit | std::ios::badbit);
            coverage.open("coverage.gray", std::ios::binary);
            alpha.resize(size_t(side)*side);
        }
        Point sizePx, origin;
        float ppu;
        Core::csmReadCanvasInfo(m.GetModel(), &sizePx, &origin, &ppu);
        if (!(sizePx.X > 0 && sizePx.Y > 0 && ppu > 0)) throw Error("invalid canvas");
        float factor = side/std::max(sizePx.X,sizePx.Y);
        scale = factor*ppu;
        cx = side*.5f + (origin.X-sizePx.X*.5f)*factor - .5f;
        cy = side*.5f + (origin.Y-sizePx.Y*.5f)*factor - .5f;
    }

    // Bind a point on the neutral preview to a triangle once, then follow
    // that material point even where it passes behind another drawable.
    struct Marker { int mesh, a, b, c; float r, s; int sampleX=-1; float weight=0; };
    std::vector<std::vector<Marker*>> sampleRows;
    Marker locate(const std::string& id, float x, float y) {
        int i=0;
        while (i<m.GetDrawableCount() && id!=m.GetDrawableId(i)->GetString().GetRawString()) ++i;
        if (i==m.GetDrawableCount()) throw Error("unknown drawable " + id);
        auto pos=m.GetDrawableVertexPositions(i);
        auto ix=m.GetDrawableVertexIndices(i);
        int n=m.GetDrawableVertexIndexCount(i);
        x=(2*x-cx-.5f)/scale; y=(cy+.5f-2*y)/scale;
        for (int j=0; j+2<n; j+=3) {
            int a=ix[j], b=ix[j+1], c=ix[j+2];
            if (std::max({a,b,c})>=m.GetDrawableVertexCount(i)) throw Error("invalid vertex index");
            float ax=pos[b].X-pos[a].X, ay=pos[b].Y-pos[a].Y;
            float bx=pos[c].X-pos[a].X, by=pos[c].Y-pos[a].Y;
            float dx=x-pos[a].X, dy=y-pos[a].Y, det=ax*by-ay*bx;
            if (std::abs(det)<1e-14f) continue;
            float r=(dx*by-dy*bx)/det, s=(dy*ax-dx*ay)/det;
            if (r>=-1e-5f && s>=-1e-5f && r+s<=1.00001f) return {i,a,b,c,r,s};
        }
        throw Error("point outside neutral drawable " + id);
    }

    void tracePoint(std::ostream& out, Marker& k) {
        auto p=m.GetDrawableVertexPositions(k.mesh);
        float x=p[k.a].X*(1-k.r-k.s)+p[k.b].X*k.r+p[k.c].X*k.s;
        float y=p[k.a].Y*(1-k.r-k.s)+p[k.b].Y*k.r+p[k.c].Y*k.s;
        out << (cx+.5f+x*scale)/2 << ' ' << (cy+.5f-y*scale)/2 << ' '
            << m.GetDrawableOpacity(k.mesh) << '\n';
        if (!sampleRows.empty()) {
            // Nearest sample on the supersampled raster, before video resampling.
            k.weight=0;
            k.sampleX=int(std::floor(cx+.5f+x*scale));
            int row=int(std::floor(cy+.5f-y*scale));
            if (0<=row && row<side) sampleRows[row].push_back(&k);
        }
    }

    void draw(int i, bool toMask) {
        if (i < 0 || i >= m.GetDrawableCount()) throw Error("invalid mask");
        int n = m.GetDrawableVertexCount(i), count = m.GetDrawableVertexIndexCount(i);
        if (!count) return;
        if (count%3) throw Error("invalid triangle count");
        const Texture& tex = textures.at(m.GetDrawableTextureIndex(i));
        auto pos = m.GetDrawableVertexPositions(i), uv = m.GetDrawableVertexUvs(i);
        auto indices = m.GetDrawableVertexIndices(i);
        auto flags = Core::csmGetDrawableConstantFlags(m.GetModel())[i];
        auto multiply = m.GetDrawableMultiplyColor(i), screen = m.GetDrawableScreenColor(i);
        float mul[] = {multiply.X,multiply.Y,multiply.Z}, scr[] = {screen.X,screen.Y,screen.Z};
        float opacity = m.GetDrawableOpacity(i)*m.GetModelOpacity();
        bool masked = m.GetDrawableMaskCounts()[i] > 0;
        if (!std::isfinite(opacity)) throw Error("invalid opacity");
        std::vector<Point> points(n);
        for (int k = 0; k < n; ++k) {
            points[k] = {cx + pos[k].X*scale, cy - pos[k].Y*scale};
            if (!std::isfinite(points[k].X + points[k].Y + uv[k].X + uv[k].Y))
                throw Error("invalid position or UV");
        }
        for (int t = 0; t < count; t += 3) {
            int a = indices[t], b = indices[t+1], c = indices[t+2];
            if (std::max({a,b,c}) >= n) throw Error("invalid vertex index");
            Point A = points[a], B = points[b], C = points[c];
            float ax=B.X-A.X, ay=B.Y-A.Y, bx=C.X-A.X, by=C.Y-A.Y;
            float det=ax*by-ay*bx;
            if (std::abs(det)<1e-7f || (det>0 && !(flags & Core::csmIsDoubleSided))) continue;
            int x0=std::ceil(std::clamp(std::min({A.X,B.X,C.X}),0.f,float(side)));
            int x1=std::floor(std::clamp(std::max({A.X,B.X,C.X}),-1.f,float(side-1)));
            int y0=std::ceil(std::clamp(std::min({A.Y,B.Y,C.Y}),0.f,float(side)));
            int y1=std::floor(std::clamp(std::max({A.Y,B.Y,C.Y}),-1.f,float(side-1)));
            for (int y=y0; y<=y1; ++y) for (int x=x0; x<=x1; ++x) {
                float r=((x-A.X)*by-(y-A.Y)*bx)/det, s=((y-A.Y)*ax-(x-A.X)*ay)/det;
                if (!(r>=0 && s>=0 && r+s<=1)) continue;
                Pixel p = tex.sample(uv[a].X*(1-r-s)+uv[b].X*r+uv[c].X*s,
                                     uv[a].Y*(1-r-s)+uv[b].Y*r+uv[c].Y*s);
                if (p[3] <= 0) continue;
                int k=y*side+x;
                if (toMask) { mask[k] += p[3]*(1-mask[k]); continue; }
                float weight = opacity;
                if (masked) weight *= flags & Core::csmIsInvertedMask ? 1-mask[k] : mask[k];
                float aSrc = p[3]*weight;
                // Normal source-over alpha. Additive and multiplicative drawables
                // change RGB while leaving the destination alpha intact.
                if (!alpha.empty() && !(flags & (Core::csmBlendAdditive | Core::csmBlendMultiplicative)))
                    alpha[k] += std::clamp(aSrc,0.f,1.f)*(1-alpha[k]);
                // Track the surviving contribution of the requested mesh.
                if (!sampleRows.empty() && !(flags & (Core::csmBlendAdditive | Core::csmBlendMultiplicative)))
                    for (auto* mark : sampleRows[y]) if (mark->sampleX==x)
                        mark->weight += ((mark->mesh==i ? 1.f : 0.f)-mark->weight)*std::clamp(aSrc,0.f,1.f);
                for (int j=0; j<3; ++j) {
                    float dst = rgb[k*3+j]/255.f;
                    float src = (p[j]*mul[j]*(1-scr[j]) + scr[j]*p[3])*weight;
                    float col = src + dst*(1-aSrc);
                    if (flags & Core::csmBlendAdditive) col = src + dst;
                    if (flags & Core::csmBlendMultiplicative) col = dst*(1-aSrc+src);
                    rgb[k*3+j] = std::clamp(col,0.f,1.f)*255 + .5f;
                }
            }
        }
    }

    void frame(FILE* video) {
        std::fill(rgb.begin(),rgb.end(),244);
        std::fill(alpha.begin(),alpha.end(),0.f);
        auto ranks = renderOrders(m.GetModel());
        if (!ranks) throw Error("invalid render orders");
        std::iota(order.begin(),order.end(),0);
        std::sort(order.begin(),order.end(),[&](int i,int j) {return ranks[i]<ranks[j];});
        for (auto i : order) {
            if (!selected.empty() && !selected[i]) continue;
            if (!m.GetDrawableDynamicFlagIsVisible(i) || m.GetDrawableOpacity(i)<=0) continue;
            if (layers.is_open()) {
                layers << m.GetDrawableTextureIndex(i) << ' ' << ranks[i] << ' '
                       << m.GetDrawableOpacity(i) << ' ' << m.GetDrawableId(i)->GetString().GetRawString() << '\n';
            }
            int n = m.GetDrawableMaskCounts()[i];
            if (n) {
                std::fill(mask.begin(),mask.end(),0.f);
                for (int j=0; j<n; ++j) draw(m.GetDrawableMasks()[i][j],true);
            }
            draw(i,false);
        }
        if (layers.is_open()) layers << '\n';
        if (coverage.is_open()) {
            std::vector<unsigned char> row(side/2);
            for (int y=0; y<side; y+=2) {
                for (int x=0; x<side; x+=2) {
                    int k=y*side+x;
                    float sum=alpha[k]+alpha[k+1]+alpha[k+side]+alpha[k+side+1];
                    row[x/2]=static_cast<unsigned char>(sum*(255.f/4)+.5f);
                }
                coverage.write(reinterpret_cast<const char*>(row.data()),row.size());
            }
            coverage.flush();
        }
        if (std::fwrite(rgb.data(),1,rgb.size(),video)!=rgb.size()) throw Error("output failed");
    }
};

static CubismPhysics* loadPhysics(CubismModel& m) {
    // Only --physics stages this validated file in the private working directory.
    auto data = readAsset(fs::current_path(), "physics3.json");
    checkJson(data);
    CubismPhysicsJson json(data.data(), data.size());
    auto requireParameter = [&](CubismIdHandle id) {
        // GetParameterIndex can create virtual indices beyond the Core arrays.
        for (int i=0; i<m.GetParameterCount(); ++i)
            if (m.GetParameterId(i)==id) return;
        throw Error(std::string("unknown Physics parameter ") + id->GetString().GetRawString());
    };
    for (int i=0; i<json.GetSubRigCount(); ++i) {
        for (int j=0; j<json.GetInputCount(i); ++j)
            requireParameter(json.GetInputSourceId(i,j));
        for (int j=0; j<json.GetOutputCount(i); ++j)
            requireParameter(json.GetOutputsDestinationId(i,j));
    }
    auto* physics = CubismPhysics::Create(data.data(),data.size());
    if (!physics) throw Error("Physics parse failed");
    return physics;
}

static void preview(char** argv, int argc, FILE* video) {
    auto path = fs::canonical(argv[1]), root = path.parent_path();
    auto manifest = readAsset(root, path.filename());
    checkJson(manifest);
    CubismModelSettingJson settings(manifest.data(),manifest.size());
    auto bytes = readAsset(root, settings.GetModelFileName());
    if (Core::csmGetMocVersion(bytes.data(),bytes.size()) > 5) throw Error("requires MOC 5.0 or earlier");
    auto* moc = CubismMoc::Create(bytes.data(),bytes.size(),true);
    if (!moc) throw Error("MOC consistency or Core version");
    auto* m = moc->CreateModel();
    if (!m) throw Error("model creation failed");
    const char* group = argv[2];
    int idx = std::stoi(argv[3]), fps = std::stoi(argv[5]), count = std::stoi(argv[6]);
    double at = std::stod(argv[7]);
    bool usePhysics = argc>12 && std::string(argv[12])=="--physics";
    std::unique_ptr<CubismPhysics, decltype(&CubismPhysics::Delete)>
        physics(usePhysics ? loadPhysics(*m) : nullptr, CubismPhysics::Delete);
    Preview render(*m,std::stoi(argv[4]));
    std::vector<Preview::Marker> markers;
    std::ifstream points("points");
    std::ofstream trace, weights;
    if (points) {
        m->Update();
        std::string mesh;
        float x,y;
        while (points >> mesh >> x >> y) markers.push_back(render.locate(mesh,x,y));
        trace.open("trace");
        trace << std::setprecision(9);
        if (fs::exists("point_weights")) {
            render.sampleRows.resize(render.side);
            weights.open("point_weights");
        }
    }
    std::vector<std::pair<int,float>> overrides;
    int expr=std::stoi(argv[8]), change=std::stoi(argv[9]);
    for (int j=usePhysics ? 13 : 12; j<argc; ++j) {
        std::string pair(argv[j]), id = pair.substr(0,pair.find('='));
        float value = std::stof(pair.substr(id.size()+1));
        int i=0;
        while (i<m->GetParameterCount() && id != m->GetParameterId(i)->GetString().GetRawString()) ++i;
        if (i==m->GetParameterCount()) throw Error("unknown parameter " + id);
        if (!std::isfinite(value) || value<m->GetParameterMinimumValue(i) || value>m->GetParameterMaximumValue(i))
            throw Error("out of range " + pair);
        overrides.emplace_back(i,value);
    }
    CubismMotionManager queue;
    queue.SetEventCallback([](const CubismMotionQueueManager*,const csmString&,void*) {});
    auto play = [&](const char* group, int idx) {
        if (idx<0 || idx>=settings.GetMotionCount(group)) throw Error("invalid motion index");
        auto data = readAsset(root,settings.GetMotionFileName(group,idx));
        auto* clip = CubismMotion::Create(data.data(),data.size(),nullptr,nullptr,true);
        if (!clip) throw Error("motion parse or consistency");
        float in=settings.GetMotionFadeInTimeValue(group,idx), out=settings.GetMotionFadeOutTimeValue(group,idx);
        if (in>=0) clip->SetFadeInTime(in);
        if (out>=0) clip->SetFadeOutTime(out);
        queue.StartMotionPriority(clip,true,3);
    };
    if (idx>=0) play(group,idx);
    CubismMotionManager faces;
    faces.SetEventCallback([](const CubismMotionQueueManager*,const csmString&,void*) {});
    if (expr>=0) {
        if (expr>=settings.GetExpressionCount()) throw Error("invalid expression index");
        auto data=readAsset(root,settings.GetExpressionFileName(expr));
        checkJson(data);
        auto* face=CubismExpressionMotion::Create(data.data(),data.size());
        if (!face) throw Error("expression parse failed");
        face->SetFadeInTime(0.f);
        faces.StartMotionPriority(face,true,3);
    }
    // Reset selected axes before physics to measure live input without
    // authored motion curves, or after physics to isolate the response.
    auto defaults = [&](const char* path) {
        std::vector<std::pair<int,float>> values;
        std::ifstream ids(path);
        std::string id;
        while (ids >> id) {
            int i=0;
            while (i<m->GetParameterCount() && id!=m->GetParameterId(i)->GetString().GetRawString()) ++i;
            if (i==m->GetParameterCount()) throw Error("unknown parameter " + id);
            values.emplace_back(i,m->GetParameterDefaultValue(i));
        }
        return values;
    };
    const auto pre = defaults("pre_defaults"), post = defaults("post_defaults");
    m->SaveParameters();
    auto advance = [&](float dt, bool switchMotion) {
        m->LoadParameters();
        if (switchMotion) play(argv[10],std::stoi(argv[11]));
        if (idx>=0) queue.UpdateMotion(m,dt);
        if (expr>=0) faces.UpdateMotion(m,dt);
        for (auto [index,value] : overrides) m->SetParameterValue(index,value);
        for (auto [index,value] : pre) m->SetParameterValue(index,value);
        if (physics) {
            physics->Evaluate(m,dt);
            for (int i=0; i<m->GetParameterCount(); ++i)
                if (!std::isfinite(m->GetParameterValue(i))) throw Error("nonfinite Physics result");
            // Locked axes act as inputs above and remain locked even if also outputs.
            for (auto [index,value] : overrides) m->SetParameterValue(index,value);
        }
        for (auto [index,value] : post) m->SetParameterValue(index,value);
        m->Update();
    };
    if (at>0 && physics) {
        // Replay from t=0, reserving the final (possibly partial) step for output.
        int steps = std::max(1, int(std::ceil(at*fps-1e-8)));
        advance(0,false);
        for (int i=1; i<steps; ++i) advance(1.f/fps,false);
        at -= double(steps-1)/fps;
    } else if (at>0 && idx>=0) queue.UpdateMotion(m,0);
    for (int frame=0; frame<count; ++frame) {
        advance(frame ? 1.f/fps : float(at), frame==change);
        for (auto& k : markers) render.tracePoint(trace,k);
        render.frame(video);
        if (weights.is_open()) {
            for (const auto& k : markers) weights << k.weight << ' ';
            weights << '\n';
            for (auto& row : render.sampleRows) row.clear();
        }
    }
    moc->DeleteModel(m);
    CubismMoc::Delete(moc);
}

int main(int argc, char** argv) {
    if (argc<12) return 2;
    // A Core startup banner on stdout would shift every pixel of every frame.
#ifdef _WIN32
    FILE* video = _fdopen(_dup(_fileno(stdout)), "wb");
    if (!video || _setmode(_fileno(video), _O_BINARY) == -1 ||
        _dup2(_fileno(stderr), _fileno(stdout)) < 0) return 2;
#else
    FILE* video = fdopen(dup(STDOUT_FILENO),"wb");
    if (!video || dup2(STDERR_FILENO,STDOUT_FILENO)<0) return 2;
#endif
    Heap heap;
    try {
        CubismFramework::StartUp(&heap);
        CubismFramework::Initialize();
        preview(argv,argc,video);
        return std::fclose(video)==0 ? 0 : 2;
    } catch (const std::exception& e) {
        std::cerr << "FAIL " << e.what() << std::endl;
        return 2;
    }
}
