// Bilinear sampling in premultiplied alpha keeps transparent edges free of halos.
Pixel clothPixel(Img &src,double u,double v){
 u-=.5;v-=.5;
 int x=floor(u),y=floor(v);
 double sum[4]={};
 for(int j=y;j<=y+1;j++)for(int i=x;i<=x+1;i++){
  if(i<0||i>=W||j<0||j>=H)continue;
  auto p=src.at(i,j);
  double a=p[3]*(1-abs(u-i))*(1-abs(v-j));
  sum[3]+=a;
  for(int c=0;c<3;c++)sum[c]+=a*p[c];
 }
 Pixel pixel{};
 pixel[3]=byteval(sum[3]);
 if(pixel[3])for(int c=0;c<3;c++)pixel[c]=byteval(sum[c]/sum[3]);
 return pixel;
}

// Only the PSD and composite use these registered copies. The atlas uses parts/.
void neutral(){
 struct Vertex{double x,y,u,v;};
 string name;int n,count;
 while(cin>>name){
  require(bool(cin>>n>>count)&&n>0&&n<32768&&count>0&&count%3==0,"neutral mesh");
  vector<Vertex> pts(n);
  for(auto &p:pts)require(bool(cin>>p.x>>p.y>>p.u>>p.v),"neutral vertex");
  Img src,dst;
  src.read("parts/"+name+".png");
  for(int t=0;t<count;t+=3){
   int i,j,k;
   require(bool(cin>>i>>j>>k),"neutral triangle");
   auto a=pts.at(i),b=pts.at(j),c=pts.at(k);
   double ax=b.x-a.x,ay=b.y-a.y,bx=c.x-a.x,by=c.y-a.y,det=ax*by-ay*bx;
   if(abs(det)<1e-9)continue;
   int l=max(0,int(floor(min({a.x,b.x,c.x})))),r=min(W,int(ceil(max({a.x,b.x,c.x}))));
   int top=max(0,int(floor(min({a.y,b.y,c.y})))),bottom=min(H,int(ceil(max({a.y,b.y,c.y}))));
   for(int y=top;y<bottom;y++)for(int x=l;x<r;x++){
    double dx=x+.5-a.x,dy=y+.5-a.y;
    double s=(dx*by-dy*bx)/det,h=(dy*ax-dx*ay)/det,w=1-s-h;
    if(min({s,h,w})<-1e-9)continue;
    dst.at(x,y)=clothPixel(src,w*a.u+s*b.u+h*c.u,w*a.v+s*b.v+h*c.v);
   }
  }
  dst.save("neutral/"+name+".png");
 }
 Img merged;
 ifstream order("order.txt");int show;
 while(order>>name>>show)if(show){
  Img layer;
  string file="neutral/"+name+".png";
  layer.read(filesystem::exists(file)?file:"parts/"+name+".png");
  for(int i=0;i<W*H;i++)over(merged.p[i],layer.p[i]);
 }
 merged.save("composite.png");
}
