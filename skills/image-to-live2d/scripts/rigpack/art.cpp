// Create registered material layers and pack straight-alpha atlas pages. C++17.
#include <algorithm>
#include <cmath>
#include <cairo.h>
#include <png.h>
#include <vector>
#include <iostream>
#include <fstream>
#include <sstream>
#include <array>
#include <string>
#include <stdexcept>
#include <filesystem>
#include <numeric>
#include <map>
using namespace std;
using Pixel=array<unsigned char,4>;
int W,H;
void require(bool v, string what){if(!v) throw runtime_error(what);}
int byteval(double x){return int(clamp(x+.5,0.,255.));}
struct Img{
 int w,h;
 vector<Pixel> p;
 Img(int u=W,int v=H):w(u),h(v),p(w*h){}
 Pixel& at(int x,int y){return p[x+y*w];}
 void read(string name){
  png_image s{};s.version=PNG_IMAGE_VERSION;
  require(png_image_begin_read_from_file(&s,name.c_str()),"Cannot read "+name);
  require(int(s.width)==w&&int(s.height)==h,name+" canvas mismatch");
  s.format=PNG_FORMAT_RGBA; require(png_image_finish_read(&s,nullptr,p.data(),0,nullptr),name);
 }
 void save(string name){
  png_image s{};s.version=PNG_IMAGE_VERSION;s.width=w;s.height=h;s.format=PNG_FORMAT_RGBA;
  require(png_image_write_to_file(&s,name.c_str(),0,p.data(),0,nullptr),name);
 }
};
void over(Pixel &dst,Pixel fg) {
 int a=fg[3]*255,b=dst[3]*(255-fg[3]),sum=a+b;
 if(!a)return;
 for(int k=0;k<3;k++)dst[k]=(fg[k]*a+dst[k]*b+sum/2)/sum;
 dst[3]=(sum+127)/255;
}
vector<unsigned char> mask(string path, double stroke=0){
 vector<unsigned char> m(W*H);
 if(path=="*"){fill(m.begin(),m.end(),255);return m;}
 int stride=cairo_format_stride_for_width(CAIRO_FORMAT_A8,W);
 vector<unsigned char> pixels(stride*H);
 auto s=cairo_image_surface_create_for_data(pixels.data(),CAIRO_FORMAT_A8,W,H,stride);
 auto c=cairo_create(s);cairo_set_source_rgba(c,1,1,1,1);
 replace(path.begin(),path.end(),',',' ');
 istringstream f(path);char op;double x,y,u,v,z,w;
 while(f>>op){
  if(op=='M'||op=='L'){
   require(bool(f>>x>>y),path);
   if(op=='M')cairo_move_to(c,x,y);else cairo_line_to(c,x,y);
  }else if(op=='C'){
   require(bool(f>>u>>v>>z>>w>>x>>y),path);
   cairo_curve_to(c,u,v,z,w,x,y);
  }else if(op=='Q'){
   require(bool(f>>u>>v>>x>>y),path);cairo_get_current_point(c,&z,&w);
   cairo_curve_to(c,(z+2*u)/3,(w+2*v)/3,(x+2*u)/3,(y+2*v)/3,x,y);
  }else if(op=='Z') cairo_close_path(c);
  else throw runtime_error("Use absolute M L Q C Z paths: "+path);
 }
 if(stroke>0){
  cairo_set_line_cap(c,CAIRO_LINE_CAP_ROUND);cairo_set_line_join(c,CAIRO_LINE_JOIN_ROUND);
  cairo_set_line_width(c,stroke);cairo_stroke(c);
 }else{cairo_set_fill_rule(c,CAIRO_FILL_RULE_EVEN_ODD);cairo_fill(c);}
 cairo_surface_flush(s);require(!cairo_status(c),"path error");
 for(int y=0;y<H;y++)copy_n(&pixels[y*stride],W,&m[y*W]);
 cairo_destroy(c);cairo_surface_destroy(s);return m;
}
// Fit a flat colour or a smooth studio gradient from user-marked background points.
array<double,10> basis(int i,int j){
 double x=2.*i/W-1,y=2.*j/H-1,r=x*x+y*y;
 return {1,x,y,x*x,x*y,y*y,x*r,y*r,r*r,(x*x-y*y)*r};
}
void matte(Img& src,istream& f){
 int n;double lo,hi;require(bool(f>>n>>lo>>hi)&&n>=0&&lo>=0&&hi>lo,"background");
 int d=n>=20?10:n>=10?6:n>=4?3:1;
 vector<array<int,2>> samples;
 for(int p=0;p<n;p++){
  int x,y;require(bool(f>>x>>y)&&x>=0&&x<W&&y>=0&&y<H,"background sample");
  samples.push_back({x,y});
 }
 string line;getline(f,line);getline(f,line);
 if(!n)return;
 auto keep=mask(line);
 using Model=array<array<double,13>,10>;
 auto fit=[&](){
  Model a{};
  for(auto [x,y]:samples){
   auto b=basis(x,y);auto px=src.at(x,y);
   for(int i=0;i<d;i++){
    for(int j=0;j<d;j++)a[i][j]+=b[i]*b[j];
    for(int k=0;k<3;k++)a[i][k+d]+=b[i]*px[k];
   }
  }
  for(int i=0;i<d;i++)a[i][i]+=1.e-6;
  for(int k=0;k<d;k++){
   double diag=a[k][k];
   for(int i=k;i<d+3;i++)a[k][i]/=diag;
   for(int j=0;j<d;j++)if(j!=k){
    double mul=a[j][k];
    for(int i=k;i<d+3;i++)a[j][i]-=a[k][i]*mul;
   }
  }
  return a;
 };
 const auto a=fit();
 // Refit only for diagnostics. Large outliers can hide smaller ones in the first fit.
 for(int pass=0;pass<4&&int(samples.size())>=d+2;pass++){
  auto model=pass?fit():a;
  auto residual=[&](array<int,2> point){
   auto [x,y]=point;auto b=basis(x,y);double dist=0;
   for(int k=0;k<3;k++){
    double bg=0;
    for(int i=0;i<d;i++)bg+=b[i]*model[i][d+k];
    dist+=pow(src.at(x,y)[k]-bg,2);
   }
   return sqrt(dist);
  };
  vector<double> errors;
  for(auto point:samples)errors.push_back(residual(point));
  auto mid=errors.begin()+errors.size()/2;
  nth_element(errors.begin(),mid,errors.end());
  double threshold=max((lo+hi)/2,3*(*mid));
  auto end=remove_if(samples.begin(),samples.end(),[&](auto point){
   if(residual(point)<=threshold)return false;
   cerr<<"Warning: the color at the background sample point ("<<point[0]<<", "<<point[1]<<") is far from the estimated background. "
       <<"Check in source.png that it does not overlap the hair or the character, and move the sample point onto the background if needed.\n";
   return true;
  });
  if(end==samples.end())break;
  samples.erase(end,samples.end());
 }
 for(int y=0;y<H;y++)for(int x=0;x<W;x++){
  auto b=basis(x,y);double bg[3]={};auto &px=src.at(x,y);
  double dist=0;
  for(int k=0;k<3;k++){
   for(int j=0;j<d;j++)bg[k]+=b[j]*a[j][k+d];
   dist+=pow(px[k]-bg[k],2);
  }
  double alpha=max(keep[x+W*y]/255.,clamp((sqrt(dist)-lo)/(hi-lo),0.,1.));
  if(alpha>0&&alpha<1)for(int k=0;k<3;k++)px[k]=byteval(bg[k]+(px[k]-bg[k])/max(.33,alpha));
  px[3]=byteval(px[3]*alpha);
 }
}
// Interpolate the hidden surface from opposite edges for skin or behind moving locks.
void bridge(Img &src, const vector<unsigned char>& m,bool vert){
 int n=vert?H:W,lines=vert?W:H;
 for(int a=0;a<lines;a++){
  auto ind=[&](int b){return vert?a+b*W:b+a*W;};
  for(int b=0;b<n;){
   if(m[ind(b)]<128){b++;continue;}
   int j=b;while(b<n&&m[ind(b)]>=128)b++;
   Pixel l=j?src.p[ind(j-1)]:Pixel{},r=b<n?src.p[ind(b)]:Pixel{};
   if(l[3]<180)l=r;if(r[3]<180)r=l;
   for(int x=j;x<b;x++){
    Pixel &v=src.p[ind(x)];if(!v[3])continue;
    for(int c=0;c<4;c++)v[c]=((b-x)*l[c]+(x-j+1)*r[c])/(b-j+1);
   }
  }
 }
}
// Retain a limited overlap inside the source silhouette even for a cut without a bridge.
void overlap(Img &src,const vector<unsigned char>& m,int limit){
 vector<int> q;vector<unsigned char> ok(W*H);
 auto near=[&](int i,auto fn){
   if(i>=W)fn(i-W);if(i<W*(H-1))fn(i+W);
   if(i%W)fn(i-1);if(i%W<W-1)fn(i+1);
 };
 for(int i=0;i<W*H;i++)if(m[i]>=128){
  ok[i]=src.p[i][3]>225;src.p[i]={};
 }else if(limit&&src.p[i][3]>225){
  bool edge=false;near(i,[&](int j){if(m[j]>=128)edge=true;});if(edge)q.push_back(i);
 }
 for(int n=0;n<limit&&!q.empty();n++){
  vector<int> next;
  for(int i:q)near(i,[&](int j){if(ok[j]){
   src.p[j]=src.p[i];next.push_back(j);ok[j]=0;
  }});
  q.swap(next);
 }
}
#include "underpaint.hpp"
void split(){
 ifstream f("split.txt");Img src;src.read("source.png");matte(src,f);src.save("matte.png");
 string line;
 while(getline(f,line)){
  if(line.empty())continue;
  string name,op,mode,path;double width;istringstream st(line);
  require(bool(st>>name>>op>>mode>>width),"mask config");
  getline(st,path);
  if(path.size()&&path[0]==' ')path.erase(0,1);
  auto m=mask(path,width);
  Img layer;
  if(op=="ink"){
   int col=stoi(mode,nullptr,16);
   for(int i=0;i<W*H;i++)layer.p[i]={uint8_t(col>>16),uint8_t(col>>8),uint8_t(col),m[i]};
  }else{
   for(int i=0;i<W*H;i++)if(m[i]>=128)layer.p[i]=src.p[i];
   if(mode=="skin")skin(src,m);
   else if(mode=="x"||mode=="y")bridge(src,m,mode=="y");else overlap(src,m,stoi(mode));
  }
  layer.save("parts/"+name+".png");
 }
}
struct Rect{string name;int x0,y0,x1,y1;};
void partition(){
 ifstream f("limbs.txt"); string base;getline(f,base);
 Img all;all.read("parts/"+base+".png");
 string line;
 while(getline(f,line)){
  istringstream row(line);
  string name,path;int n;
  require(bool(row>>name>>n)&&n>=0&&n<=100,"partition");
  getline(row,path);
  auto m=mask(path);Img layer;
  for(int i=0;i<W*H;i++)if(m[i]>=128)layer.p[i]=all.p[i];
  overlap(all,m,n);
  layer.save("parts/"+name+".png");
 }
 all.save("parts/"+base+".png");
}
#include "inlay.hpp"
#include "hands.hpp"
#include "neutral.hpp"
void pack(int size){
 ifstream f("order.txt"); string name;int show;
 vector<Rect> boxes;Img merged;
 map<string,pair<double,double>> tips;
 ifstream goals("tip_xy.txt");ofstream sample("ink.txt");
 string id;double u0,v0;
 while(goals>>id>>u0>>v0)tips[id]={u0,v0};
 while(f>>name>>show){
  double best=1e9;int gx=-1,gy=-1;bool finger=tips.count(name);auto point=tips[name];
  Img p;p.read("parts/"+name+".png");Rect r{name,W,H,0,0};
  for(int y=0;y<H;y++)for(int x=0;x<W;x++){
   auto a=p.at(x,y);if(!a[3])continue;
   r.x0=min(r.x0,x);r.y0=min(r.y0,y);r.x1=max(r.x1,x+1);r.y1=max(r.y1,y+1);
   if(finger&&a[3]>=100){
    double e=hypot(x+.5-point.first,y+.5-point.second);
    if(e<best){best=e;gx=x;gy=y;}
   }
   if(show)over(merged.at(x,y),a);
  }
  if(finger)sample<<name<<" "<<gx+.5<<" "<<gy+.5<<" "<<best<<endl;
  require(r.x0<r.x1,name+" is empty");boxes.push_back(r);
 }
 merged.save("composite.png");
 stable_sort(boxes.begin(),boxes.end(),[](auto a,auto b){return a.y1-a.y0>b.y1-b.y0;});
 int page=0,u=6,v=6,row=0; Img atlas(size,size);
 auto save=[&](){atlas.save("export/atlas"+to_string(page++)+".png");};
 for(auto r:boxes){
  int w=r.x1-r.x0,h=r.y1-r.y0;
  require(max(w,h)+12<=size,"atlas too small: "+r.name);
  if(u+w+6>size){u=6;v+=row+12;row=0;}
  if(v+h+6>size){save();atlas=Img(size,size);v=u=6;row=0;}
  Img p;p.read("parts/"+r.name+".png");
  for(int y=0;y<h;y++)for(int x=0;x<w;x++)atlas.at(u+x,v+y)=p.at(r.x0+x,r.y0+y);
  cout<<r.name<<" "<<r.x0<<" "<<r.y0<<" "<<r.x1<<" "<<r.y1<<" "<<u<<" "<<v<<" "<<page<<"\n";
  u+=w+12;row=max(row,h);
 }
 save();
}
int main(int argc,char **argv){
 try{
  require(argc==5,"art split|pack W H size"); W=stoi(argv[2]);H=stoi(argv[3]);int size=stoi(argv[4]);
  require(W>0&&H>0&&W<=8192&&H<=8192&&W*H<=17000000&&size>0&&size<=8192,"canvas");
  if(string(argv[1])=="neutral")neutral();
  else if(string(argv[1])=="split")split();else if(string(argv[1])=="partition")partition();else if(string(argv[1])=="hands")hands();else if(string(argv[1])=="inlay")inlay();else pack(size);
 }catch(const exception& e){cerr<<e.what()<<endl;return 1;}
}

