// Continue the colour and orientation of visible strands into the garment's occluded footprint.
#include <png.h>
#include <algorithm>
#include <array>
#include <cmath>
#include <filesystem>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>
using namespace std;
using Pixel=array<unsigned char,4>;

struct Texture {
    int w=0,h=0;
    vector<Pixel> tex;
    explicit Texture(const string &name){
        png_image im{}; im.version=PNG_IMAGE_VERSION;
        if(!png_image_begin_read_from_file(&im,name.c_str()))throw runtime_error(name);
        if(im.width<1||im.height<1||im.width>8192||im.height>8192){
            png_image_free(&im);
            throw runtime_error("Unsupported canvas");
        }
        w=int(im.width); h=int(im.height);
        im.format=PNG_FORMAT_RGBA;
        tex.resize(size_t(w)*h);
        if(!png_image_finish_read(&im,nullptr,tex.data(),0,nullptr))throw runtime_error(name);
    }
    void save(const string &name) const{
        png_image im{}; im.version=PNG_IMAGE_VERSION; im.format=PNG_FORMAT_RGBA;
        im.width=w; im.height=h;
        if(!png_image_write_to_file(&im,name.c_str(),0,tex.data(),0,nullptr))throw runtime_error(name);
    }
    int at(int x,int y) const{return y*w+x;}
    const Pixel &get(int x,int y) const{return tex[at(x,y)];}
};
double soft(double t){t=clamp(t,0.,1.);return t*t*(3.-2.*t);}
int main(int argc,char **argv) try {
    if(argc<11)throw runtime_error("No selected layers");
    Texture source(argv[1]);
    const int W=source.w,H=source.h;
    filesystem::path folder=argv[2];
    const double jx=stod(argv[3]),jy=stod(argv[4]),headW=stod(argv[5]),scale=stod(argv[6]);
    if(!isfinite(scale)||scale<20||scale>2*H||!isfinite(headW)||headW<=0||headW>2*W||
       !(jx>=0&&jx<W&&jy>=0&&jy<H))throw runtime_error("Invalid head frame");
    const int nCloth=stoi(argv[7]),nCover=stoi(argv[8]);
    if(nCloth<1||nCover<1||nCloth>argc-9||nCover>=argc-9-nCloth)throw runtime_error("Invalid layer counts");
    const int layer0=9+nCloth+nCover;
    auto path=[&](int n){return (folder/(string(argv[n])+".png")).string();};
    vector<unsigned char> cloth(W*H),cover(W*H);
    auto read=[&](int n){
        Texture layer(path(n));
        if(layer.w!=W||layer.h!=H)throw runtime_error("Canvas sizes differ");
        return layer;
    };
    auto insert=[&](const Texture &layer,vector<unsigned char>&dst){
        for(size_t i=0;i<dst.size();i++)dst[i]=max(dst[i],layer.tex[i][3]);
    };
    for(int n=9;n<layer0;n++)insert(read(n),n<9+nCloth?cloth:cover);
    const int left=max(2,int(jx-headW*.68)),right=min(W-2,int(jx+headW*.68));
    const int top=max(2,int(jy-scale*.40)),limit=min(H-2,int(jy+scale*.41));
    const int trim=max(2,int(round(scale*.010)));
    const int span=max(5,int(round(scale*.055)));
    vector<int> seam(W,H);
    for(int x=left;x<right;x++)for(int y=top;y<limit;y++)if(cloth[source.at(x,y)]>=230){seam[x]=y;break;}
    int total=0;
    for(int n=argc-1;n>=layer0;n--){
        auto hair=read(n);
        auto valid=[&](int x,int y){
            int q=source.at(x,y);
            return cloth[q]<16&&cover[q]<16&&hair.tex[q][3]>235&&source.tex[q][3]>235;
        };
        vector<int> anchor(W,-1),run(W);
        vector<double> x2(W),xy(W),drift(W);
        vector<int> donors;
        // Sample the source directly. Reject short scraps at garment edges and all covered columns.
        for(int x=left;x<right;x++){
            if(seam[x]>=limit)continue;
            int a=seam[x]-1-trim;
            if(a<=top)continue;
            for(int y=a;y>top&&valid(x,y)&&run[x]<2*span;y--)run[x]++;
            if(run[x]<2*trim+1)continue;
            anchor[x]=a; donors.push_back(x);
            // Least-squares tangent dx/dy from local colour gradients.
            for(int y=a-1;y>max(a-span,a-run[x]+1);y--){
                if(!valid(x-1,y)||!valid(x+1,y))continue;
                for(int k=0;k<3;k++){
                    double gx=source.get(x+1,y)[k]-source.get(x-1,y)[k];
                    double gy=source.get(x,y+1)[k]-source.get(x,y-1)[k];
                    double weight=1./(1.+(gx*gx+gy*gy)/1024.);
                    x2[x]+=weight*gx*gx;
                    xy[x]-=weight*gx*gy;
                }
            }
        }
        if(donors.size()>=size_t(trim*2)){
            // Use a common local direction for neighbouring strands to avoid folded lines.
            for(int x=left;x<right;x++){
                double a=0,b=0;
                for(int u=max(left,x-span);u<=min(right-1,x+span);u++){
                    double w=soft(1.-abs(x-u)/double(span+1));
                    a+=w*xy[u];b+=w*x2[u];
                }
                drift[x]=clamp(a/max(1.,b),-.38,.38);
            }
            auto donor=[&](int x,double d,int k){
                if(x<left||x>=right||anchor[x]<0)return -1.;
                // Slow down the source near the end of its visible strand, without mirroring highlights.
                double retreat=min(.52*run[x],.032*scale)*(1-exp(-d/(.15*scale)));
                double pos=anchor[x]-retreat;
                int u=int(floor(pos));
                return source.get(x,u)[k]*(1-(pos-u))+source.get(x,u+1)[k]*(pos-u);
            };
            int count=0;
            for(int x=left;x<right;x++){
                if(seam[x]>=limit)continue;
                auto j=lower_bound(donors.begin(),donors.end(),x);
                int q=j==donors.end()?donors.back():*j;
                if(j!=donors.begin()&&x-*(j-1)<q-x)q=*(j-1);
                if(abs(q-x)>scale*.13)continue;
                for(int y=seam[x];y<min(H-1,int(seam[x]+.31*scale));y++){
                    int i=source.at(x,y);
                    // Partial alpha leaves a visible contribution from hair, so never write through it.
                    if(cloth[i]!=255||hair.tex[i][3]<32)continue;
                    double d=y-seam[x]+trim+1;
                    double mix=soft((.31-d/scale)/.12)*soft((.13-abs(q-x)/scale)/.075);
                    if(mix<=0)continue;
                    double u=x-drift[x]*.12*scale*tanh(d/(.12*scale));
                    int l=int(floor(u)),r=l+1;
                    for(int k=0;k<3;k++){
                        double a=donor(l,d,k),b=donor(r,d,k);
                        if(a<0||b<0){
                            int mirror=2*q-int(round(u));
                            double z=donor(mirror,d,k);
                            if(z<0)z=donor(q,d,k);
                            if(a<0)a=z;
                            if(b<0)b=z;
                        }
                        auto &v=hair.tex[i][k];
                        double t=a*(r-u)+b*(u-l);
                        v=clamp(lround(v*(1.-mix)+t*mix),0L,255L);
                    }
                    count++;
                }
            }
            if(count>0){
                hair.save(path(n));
                cout<<argv[n]<<" donors="<<donors.size()<<" concealed pixels="<<count<<'\n';
                total+=count;
            }
        }
        insert(hair,cover);
    }
    if(!total)throw runtime_error("No visible hair continues behind the shoulder");
    return 0;
}catch(const exception&e){cerr<<e.what()<<'\n';return 1;}
