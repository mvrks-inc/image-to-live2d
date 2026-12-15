// Build an editable, layered PSD from straight-alpha PNGs supplied back to front.
// Usage: ./psd Back ... Fringe   or   ./psd --verify Back ... Fringe
#include <png.h>
#include <cstdint>
#include <algorithm>
#include <array>
#include <string>
#include <vector>
#include <fstream>
#include <filesystem>
#include <iostream>
#include <stdexcept>
#include <set>
using namespace std;
using Byte=uint8_t;
using Pixel=array<Byte,4>;
using Image=vector<Pixel>;
int W,H; set<string> hidden_names;
const int chan[]={-1,0,1,2};
void ensure(bool ok,const string &message){if(!ok)throw runtime_error(message);}
struct Layer{
 string name;
 int left=W,top=H,right=0,bottom=0;
 bool hidden;
 Image rgba;
 explicit Layer(const string &id):name(id),hidden(hidden_names.count(id)),rgba(W*H){
  ensure(!id.empty()&&id.size()<=255&&id.find_first_not_of("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_-")==string::npos,"invalid name "+id);
  auto file="neutral/"+name+".png";
  if(!filesystem::exists(file))file="parts/"+name+".png";
  png_image im={};im.version=PNG_IMAGE_VERSION;
  ensure(png_image_begin_read_from_file(&im,file.c_str()),file);
  ensure(int(im.width)==W&&int(im.height)==H,file+" must be same canvas size");
  im.format=PNG_FORMAT_RGBA;
  ensure(png_image_finish_read(&im,nullptr,rgba.data(),0,nullptr),file+" decode");
  for(int y=0;y<H;y++)for(int x=0;x<W;x++)if(rgba[x+y*W][3]){
   left=min(left,x);right=max(right,x+1);top=min(top,y);bottom=max(bottom,y+1);
  }
  ensure(left<right&&top<bottom,id+" is fully transparent");
 }
 int area()const{return (right-left)*(bottom-top);}
};
void over(Pixel &bg,const Pixel &fg){
 int a=fg[3];if(a==0)return;
 if(a==255||bg[3]==0){bg=fg;return;}
 int base=bg[3]*(255-a),top=a*255,den=base+top;
 for(int c=0;c<3;c++)bg[c]=(fg[c]*top+bg[c]*base+den/2)/den;
 bg[3]=(den+127)/255;
}
struct Writer{
 vector<Byte> data;
 void b(int x){data.push_back(static_cast<Byte>(x));}
 void u16(int x){b((x>>8)&255);b(x);}
 void u32(uint32_t x){u16(x>>16);u16(x&65535);}
 void text(const string &s){data.insert(data.end(),s.begin(),s.end());}
 size_t mark(){auto p=data.size();u32(0);return p;}
 void finish(size_t p){
  ensure(data.size()>=p+4&&data.size()-p-4<0x80000000,"PSD section too large");
  auto length=data.size()-p-4;
  for(int i=0;i<4;i++)data[p+i]=Byte(length>>(24-8*i));
 }
 void write(const vector<Layer> &layers,const Image &flat){
  text("8BPS");u16(1);u32(0);u16(0);u16(4);u32(H);u32(W);u16(8);u16(3);
  u32(0);u32(0); // RGB, no color table or external resources
  auto masks=mark(),info=mark();
  u16(-int(layers.size())); // negative layer count denotes merged transparency
  unsigned id=1;
  for(const auto &l:layers){
   u32(l.top);u32(l.left);u32(l.bottom);u32(l.right);u16(4);
   for(int ch:chan){u16(ch);u32(2+l.area());}
   text("8BIMnorm");b(255);b(0);b(l.hidden?2:0);b(0);
   auto extra=mark();u32(0);u32(0);
   b(l.name.size());text(l.name);while((data.size()-extra)%4)b(0);
   text("8BIMlyid");u32(4);u32(id++);
   finish(extra);
  }
  for(const auto &l:layers)for(int ch:chan){
   u16(0); // raw, cropped to the non-empty rectangle
   for(int y=l.top;y<l.bottom;y++)for(int x=l.left;x<l.right;x++)
    b(l.rgba[x+y*W][ch<0?3:ch]);
  }
  if(data.size()%2)b(0);
  finish(info);u32(0);finish(masks);
  u16(0); // raw merged RGB and alpha planes
  for(int c=0;c<4;c++)for(const auto &px:flat)b(px[c]);
  ofstream file("layers.psd",ios::binary);file.write((const char*)data.data(),data.size());file.close();
  ensure(file.good(),"could not write layers.psd");
 }
};
struct Reader{
 ifstream file;
 explicit Reader(const char*name):file(name,ios::binary){file.exceptions(ios::failbit|ios::badbit);}
 uint32_t get(int n){uint32_t v=0;while(n--)v=(v<<8)|unsigned(file.get());return v;}
 string text(int n){string s(n,' ');file.read(s.data(),n);return s;}
 streamoff endOfBlock(){auto n=get(4);return streamoff(file.tellg())+n;}
 void verify(const vector<Layer>&layers,const Image &flat){
  ensure(text(4)=="8BPS"&&get(2)==1&&get(4)==0&&get(2)==0&&get(2)==4&&get(4)==H&&get(4)==W&&get(2)==8&&get(2)==3,"PSD header");
  file.seekg(endOfBlock());file.seekg(endOfBlock());
  auto masks=endOfBlock(),info=endOfBlock();
  ensure(int16_t(get(2))==-int(layers.size()),"layer count");
  for(auto &l:layers){
   ensure(int(get(4))==l.top&&int(get(4))==l.left&&int(get(4))==l.bottom&&int(get(4))==l.right,"bounds "+l.name);
   ensure(get(2)==4,"channels");
   for(int ch:chan)ensure(int16_t(get(2))==ch&&int(get(4))==l.area()+2,"channel descriptors");
   ensure(text(8)=="8BIMnorm"&&get(1)==255&&get(1)==0&&get(1)==(l.hidden?2:0)&&get(1)==0,"visibility "+l.name);
   auto extra=endOfBlock();
   file.seekg(endOfBlock());file.seekg(endOfBlock());
   ensure(text(get(1))==l.name,"layer name/order");
   file.seekg(extra);
   cout<<l.name<<" ("<<l.left<<","<<l.top<<") "<<l.right-l.left<<"x"<<l.bottom-l.top<<(l.hidden?" hidden":" visible")<<"\n";
  }
  Image restored(W*H);vector<Byte> plane(W*H);
  for(auto &l:layers){
   for(int ch:chan){
    ensure(get(2)==0,"raw layer compression");
    file.read((char*)plane.data(),l.area());
    int off=0;
    for(int y=l.top;y<l.bottom;y++)for(int x=l.left;x<l.right;x++)
     if(plane[off++]!=l.rgba[x+y*W][ch<0?3:ch])throw runtime_error("RGBA mismatch "+l.name);
   }
   if(!l.hidden)for(int y=l.top;y<l.bottom;y++)for(int x=l.left;x<l.right;x++)over(restored[x+y*W],l.rgba[x+y*W]);
  }
  ensure(file.tellg()==info&&get(4)==0&&file.tellg()==masks&&get(2)==0,"section boundaries");
  ensure(restored==flat,"merged image mismatch");
  for(int c=0;c<4;c++){
   file.read((char*)plane.data(),W*H);
   for(int i=0;i<W*H;i++)if(plane[i]!=flat[i][c])throw runtime_error("merged plane mismatch");
  }
  auto last=file.tellg();file.seekg(0,ios::end);ensure(last==file.tellg(),"trailing data");
  cout<<"Verified layers.psd, "<<layers.size()<<" layers, "<<last<<" bytes, RGBA and merged differences 0\n";
 }
};
int main(int argc,char **argv){
 try{
  bool check=argc>1&&string(argv[1])=="--verify";
  int first=check?2:1;
  ensure(argc>first&&argc-first<=8000,"usage: ./psd [--verify] Back ... Fringe");
  ifstream canvas("psd.txt");ensure(bool(canvas>>W>>H)&&W>0&&H>0&&W<=8192&&H<=8192&&W*H<=17000000,"psd.txt dimensions");
  string name;while(canvas>>name)hidden_names.insert(name);
  vector<Layer> layers;set<string> ids;Image flat(W*H);
  for(int i=first;i<argc;i++){
   ensure(ids.insert(argv[i]).second,"duplicate layer name");
   layers.emplace_back(argv[i]);auto &l=layers.back();
   if(!l.hidden)for(int y=l.top;y<l.bottom;y++)for(int x=l.left;x<l.right;x++)over(flat[x+y*W],l.rgba[x+y*W]);
  }
  if(!check)Writer().write(layers,flat);
  Reader("layers.psd").verify(layers,flat);
 }catch(const exception &e){cerr<<e.what()<<"\n";return 1;}
}
