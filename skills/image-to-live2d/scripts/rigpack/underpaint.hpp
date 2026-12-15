// For small opaque holes such as the surface beneath a closed eyelid.
// Reject stray lash/hair colours, then interpolate nearby skin in both directions.
void skin(Img& src, const vector<unsigned char>& m){
 vector<int> inside,border;
 for(int i=0;i<W*H;i++){
  if(m[i]>=128){inside.push_back(i);continue;}
  if(src.p[i][3]<220)continue;
  if((i>=W && m[i-W]>=128)||(i<W*(H-1)&&m[i+W]>=128)||
     (i%W && m[i-1]>=128)||(i%W<W-1&&m[i+1]>=128))border.push_back(i);
 }
 require(border.size()>=4 && inside.size()<=500000,"skin: use a small cut surrounded by opaque skin");
 auto median=[](vector<double> v){
   auto mid=v.begin()+v.size()/2;nth_element(v.begin(),mid,v.end());return *mid;
 };
 array<double,3> center{};
 for(int k=0;k<3;k++){
  vector<double> values;
  for(int i:border)values.push_back(src.p[i][k]);
  center[k]=median(values);
 }
 vector<double> diff;
 for(int i:border){
  double d=0;
  for(int k=0;k<3;k++){double v=src.p[i][k]-center[k];d+=v*v;}
  diff.push_back(sqrt(d));
 }
 double limit=max(14.,median(diff)*2.25);
 vector<int> samples;
 for(size_t j=0;j<border.size();j++)if(diff[j]<=limit)samples.push_back(border[j]);
 int stride=max(1,int(samples.size()/320));
 for(int i:inside){
  double sum=0,v[3]={};
  for(size_t j=0;j<samples.size();j+=stride){
   int b=samples[j];
   double dx=i%W-b%W,dy=i/W-b/W;
   double d=dx*dx+dy*dy+5;
   double w=1./(d*sqrt(d));sum+=w;
   for(int k=0;k<3;k++)v[k]+=w*src.p[b][k];
  }
  for(int k=0;k<3;k++)src.p[i][k]=byteval(v[k]/sum);
 }
}
