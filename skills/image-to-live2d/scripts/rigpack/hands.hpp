// Sample each hand after scaling and before separating the fingers. The
// silhouette contributes ink, but should not set the shade of the palm.
struct HandPalette {
 using Color=array<double,3>;
 Color ink{},shade{},light{};
 template<class T> static double value(const T& p){return (p[0]+2.*p[1]+p[2])/4.;}
 bool measure(const Img& img,const vector<unsigned char>& digit){
  vector<Pixel> all,inside;
  for(int i=0;i<W*H;i++){
   auto p=img.p[i];if(p[3]<250)continue;
   all.push_back(p);
   if(digit[i])continue;
   int x=i%W,y=i/W;
   if(x<2||x>=W-2||y<2||y>=H-2)continue;
   bool full=true;
   for(int d:{-2,2,-2*W,2*W})if(img.p[i+d][3]<250)full=false;
   if(full)inside.push_back(p);
  }
  if(inside.size()<16)return false;
  auto byLight=[](Pixel p,Pixel q){
   return value(p)==value(q)?p<q:value(p)<value(q);
  };
  sort(all.begin(),all.end(),byLight);
  sort(inside.begin(),inside.end(),byLight);
  auto mean=[](const vector<Pixel>& a,double low,double high){
   Color c{};
   int start=int(low*a.size()),end=int(ceil(high*a.size()));
   for(int i=start;i<end;i++)for(int k=0;k<3;k++)c[k]+=a[i][k];
   for(double& x:c)x/=end-start;
   return c;
  };
  // Use bands rather than extremes: isolated specks and specular highlights
  // are poor anchors. Measure brightness relatively, including for dark skin.
  ink=mean(all,0,.04);
  shade=mean(inside,.1,.3);
  light=mean(inside,.6,.9);
  return value(ink)<value(shade);
 }
 void match(Img& img,const vector<unsigned char>& digit,const string& id)const{
  HandPalette src;
  if(!src.measure(img,digit)){
   cerr<<id<<": not enough tonal detail to match the palm. Keeping the supplied colors.\n";
   return;
  }
  // Keep some of the drawing's local contrast even on a flat reference.
  double range=max(0.,value(src.light)-value(src.shade));
  double target=value(light)-value(shade);
  Color mid=shade;
  for(double& c:mid)c+=target-clamp(target,.35*range,range);
  for(auto& p:img.p)if(p[3]){
   double l=value(p);
   bool dark=l<value(src.shade);
   const auto& a=dark?src.ink:src.shade;
   const auto& b=dark?src.shade:src.light;
   auto& u=dark?ink:mid;
   auto& v=dark?mid:light;
   double t=clamp((l-value(a))/max(1.,value(b)-value(a)),0.,1.);
   for(int k=0;k<3;k++){
    double base=a[k]+t*(b[k]-a[k]),goal=u[k]+t*(v[k]-u[k]);
    p[k]=byteval(goal+p[k]-base);
   }
  }
 }
};

// Register a pose from its wrist transform, then allocate pigment to the five
// measured joint chains and palm. Preserve a narrow underlap at internal seams.
struct Chain {
 string id; double x[4],y[4],r;
 double score(double u,double v)const{
  double best=1e6;
  for(int j=0;j<3;j++){
   double dx=x[j+1]-x[j],dy=y[j+1]-y[j];
   double a=u-x[j],b=v-y[j];
   double q=(a*dx+b*dy)/max(.00001,dx*dx+dy*dy);
   if(!j&&q<-.12)continue;
   double t=clamp(q,0.,1.);
   best=min(best,hypot(a-t*dx,b-t*dy)/r);
  }
  return best;
 }
};
void hands(){
 ifstream fin("hands.txt");
 string base,source;
 // pieces.prepare writes each neutral hand immediately before its variants.
 // Retain only that palm's painted pixels.
 HandPalette original;
 bool match=false;
 vector<pair<int,Pixel>> palm;
 while(fin>>base>>source){
  Img all;
  double wristX=0,wristY=0,width=0;
  vector<unsigned char> who(W*H);
  vector<Chain> bones(5);
  if(source=="-"){
   string tail,option;getline(fin,tail);istringstream(tail)>>option;
   palm.clear();
   all.read("parts/"+base+".png");
   for(int j=0;j<5;j++){
    string path;fin>>bones[j].id;getline(fin,path);
    auto region=mask(path);
    for(int i=0;i<W*H;i++)if(!who[i]&&region[i]>=128)who[i]=j+1;
   }
   match=option!="keep"&&original.measure(all,who);
   if(!match&&option!="keep")cerr<<base<<": no distinct palm and ink samples. Check the hand colors.\n";
  }else{
   int w,h,x0,y0,x1,y1;
   double a,b,c,d,offx,offy,wx,wy,ww;
   fin>>w>>h>>x0>>y0>>x1>>y1>>a>>b>>c>>d>>offx>>offy>>wx>>wy>>ww;
   require(fin&&0<=x0&&x0<x1&&x1<=w&&0<=y0&&y0<y1&&y1<=h,"sprite box "+base);
   Img sheet(w,h);sheet.read(source);
   for(auto &p:bones){
    fin>>p.id;for(int j=0;j<4;j++)fin>>p.x[j]>>p.y[j];fin>>p.r;
    require(fin&&p.r>0,"digit "+base);
   }
   // Use the same transform as the sprite, including the optional joint offset.
   wristX=a*wx+b*wy+offx;
   wristY=c*wx+d*wy+offy;
   width=ww*hypot(a,c);
   require(width>0,"wrist width "+base);
   double det=a*d-b*c;
   require(abs(det)>.00001,"sprite scale");
   for(int y=0;y<H;y++)for(int x=0;x<W;x++){
    double u=(d*(x+.5-offx)-b*(y+.5-offy))/det;
    double v=(a*(y+.5-offy)-c*(x+.5-offx))/det;
    if(u<x0||v<y0||u>=x1||v>=y1)continue;
    int sums[4]={};
    for(int sy=0;sy<4;sy++)for(int sx=0;sx<4;sx++){
     double dx=(sx-1.5)/4,dy=(sy-1.5)/4;
     int px=int(floor(u+(d*dx-b*dy)/det)),py=int(floor(v+(a*dy-c*dx)/det));
     if(px<x0||px>=x1||py<y0||py>=y1)continue;
     auto val=sheet.at(px,py);
     for(int k=0;k<3;k++)sums[k]+=val[k]*val[3];
     sums[3]+=val[3];
    }
    if(sums[3]<96)continue;
    auto &p=all.at(x,y);
    for(int k=0;k<3;k++)p[k]=byteval(double(sums[k])/sums[3]);
    // Feather the proximal wrist into the forearm's underpaint.
    const double fade=clamp((wy-v)/ww*1.8+.50,0.,1.);
    p[3]=byteval(sums[3]/16.*fade*fade*(3-2*fade));
    double best=1.18;
    for(int j=0;j<5;j++){
     double e=bones[j].score(x+.5,y+.5);
     if(e<best){best=e;who[y*W+x]=j+1;}
    }
   }
   // A transparent grid may carry isolated pigment at cell boundaries.
   // Retain only the connected hand, including its antialiased edge.
   vector<unsigned char> seen(W*H);vector<int> largest;
   for(int start=0;start<W*H;start++)if(!seen[start]&&all.p[start][3]){
    vector<int> region{start};seen[start]=1;
    for(size_t t=0;t<region.size();t++)for(int v:{-W-1,-W,-W+1,-1,1,W-1,W,W+1}){
     int k=region[t]+v;
     if(k>=0&&k<W*H&&!seen[k]&&all.p[k][3]){
      seen[k]=1;region.push_back(k);
     }
    }
    if(region.size()>largest.size())largest.swap(region);
   }
   for(int i:largest)seen[i]=0;
   for(int i=0;i<W*H;i++)if(seen[i])all.p[i]={};
   if(match)original.match(all,who,base);
  }
  auto adjacent=[](int i,auto test){
   return (i%W&&test(i-1))||(i%W+1<W&&test(i+1))||
          (i>=W&&test(i-W))||(i+W<W*H&&test(i+W));
  };
  for(int j=0;j<=5;j++){
   Img layer;int count=0;
   for(int y=0;y<H;y++)for(int x=0;x<W;x++){
    int i=y*W+x;if(!all.p[i][3])continue;
    if(who[i]==j){
     layer.p[i]=all.p[i];
     if(all.p[i][3]>=80)count++;
     if(!j&&source=="-")palm.emplace_back(i,all.p[i]);
     continue;
    }
    if(who[i]<j||all.p[i][3]<240)continue;
    // Keep two pixels of palm under the finger roots for independent flex.
    // Walk only across opaque neighbors so gaps between fingers stay clear.
    auto own=[&](int k){return who[k]==j&&all.p[k][3]>240;};
    auto seam=[&](int k){return all.p[k][3]>240&&adjacent(k,own);};
    if(adjacent(i,own)||(!j&&adjacent(i,seam)))layer.p[i]=all.p[i];
   }
   string id=base+(j?bones[j-1].id:"");
   require(count>=4,"check finger coverage "+id+" "+to_string(count));
   if(!j&&source!="-"){
    // Back the feathered wrist with the neutral hand where it meets the arm.
    // Fade out just past the wrist radius, before the replacement knuckles.
    for(auto [i,skin]:palm){
     double r=hypot(i%W+.5-wristX,i/W+.5-wristY)/width;
     double t=clamp((.65-r)/.22,0.,1.);
     skin[3]=byteval(skin[3]*t*t*(3-2*t));
     if(!skin[3])continue;
     over(skin,layer.p[i]);
     layer.p[i]=skin;
    }
   }
   layer.save("parts/"+id+".png");
  }
 }
}
