// Small concealed surfaces described in the project as paths in artboard pixels.
// Use full painted RGBA replacement layers instead for complex patterns.
void inlay(){
 ifstream f("inlay.txt");
 string layer,from,to,line,mode;
 double u,v,a,b;
 while(f>>layer>>mode>>from>>to>>u>>v>>a>>b){
  getline(f,line);if(line==" *")line="*";auto m=mask(line);Img pic;pic.read("parts/"+layer+".png");
  Img original;
  if(mode=="source")original.read("matte.png");
  if(mode=="extend"){
   original=pic;
   require(hypot(a-u,b-v)>=1,"extend axis");
  }
  int c0=stoi(from,nullptr,16),c1=stoi(to,nullptr,16);
  double l=max(1.,(a-u)*(a-u)+(b-v)*(b-v));
  for(int y=0;y<H;y++)for(int x=0;x<W;x++){
   int i=y*W+x;
   if(!m[i])continue;
   if(mode=="source"){
    auto q=original.p[i];q[3]=byteval(q[3]*m[i]/255.);
    over(pic.p[i],q);continue;
   }
   if(mode=="extend"){
    if(pic.p[i][3]==255)continue;
    int steps=ceil(hypot(a-u,b-v));
    for(int j=1;j<=steps;j++){
     int sx=x-lround((a-u)*j/steps),sy=y-lround((b-v)*j/steps);
     if(sx<0||sx>=W||sy<0||sy>=H)break;
     Pixel v=original.at(sx,sy);
     if(v[3]<245)continue;
     v[3]=m[i];over(v,pic.p[i]);pic.p[i]=v;break;
    }
    continue;
   }
   if(mode=="feather"||mode=="radial"){
    double f=mode=="feather"?((x-u)*(a-u)+(y-v)*(b-v))/l:(hypot(x-u,y-v)-a)/(b-a);
    f=clamp(f,0.,1.);
    pic.p[i][3]=byteval(pic.p[i][3]*(1-(1-f*f*(3.-2.*f))*m[i]/255.));
    continue;
   }
   if(from=="-1"){pic.p[i][3]=byteval(pic.p[i][3]*(1-m[i]/255.));continue;}
   double t=clamp(((x-u)*(a-u)+(y-v)*(b-v))/l,0.,1.);
   Pixel q{0,0,0,m[i]};
   for(int j=0;j<3;j++){
    const int shift=16-j*8;
    q[j]=byteval((1-t)*((c0>>shift)&255)+t*((c1>>shift)&255));
   }
   if(mode=="behind"){over(q,pic.p[i]);pic.p[i]=q;}
   else over(pic.p[i],q);
  }
  pic.save("parts/"+layer+".png");
 }
}
