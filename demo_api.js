// デモ版: サーバの代わりに、ブラウザの中で推薦・似ている理由・クラスタを計算する（export_demo.py が data.js と一緒に置く）
(function(){
  const D=window.DEMO_DATA, C=D.config, V=D.videos, N=V.length;
  const POS={};V.forEach((v,i)=>POS[v.videoId]=i);
  const thumb=id=>`https://i.ytimg.com/vi/${id}/mqdefault.jpg`;
  function item(j,sim,method){const v=V[j];
    const d={videoId:v.videoId,title:v.title,artist:v.artist,thumbnail:thumb(v.videoId),x_va:v.x_va,y_va:v.y_va,x_pca:v.x_pca,y_pca:v.y_pca,
      x_multi:v.x_multi,y_multi:v.y_multi,is_new:v.is_new,category:v.category,cluster:v.cluster,cluster_name:C.clusters[v.cluster]};
    if(sim!==undefined)d.sim=sim===null?null:Math.round(sim*1e4)/1e4;
    const dm=(!method||method==="multi_rel"||method==="random")?C.dist:method;
    if(method&&v.p[dm])d.dist=v.p[dm];
    return d}
  function dot(a,b){let s=0;for(let k=0;k<a.length;k++)s+=a[k]*b[k];return s}
  function jsd(p,q){let s=0;for(let k=0;k<p.length;k++){const a=Math.max(p[k],1e-6),b=Math.max(q[k],1e-6),m=(a+b)/2;s+=a*Math.log2(a/m)+b*Math.log2(b/m)}
    return Math.sqrt(Math.max(0,Math.min(1,s/2)))}
  function cands(i){const out=[];for(let j=0;j<N;j++){if(j!==i&&(C.new_candidates||!V[j].is_new)&&V[j].song!==V[i].song)out.push(j)}return out}
  function recommend(i,method,k){
    const cs=cands(i);
    if(method==="random"){let s=0;for(const ch of V[i].videoId)s=(s*31+ch.charCodeAt(0))>>>0;
      const r=()=>{s=(s*1664525+1013904223)>>>0;return s/4294967296};const a=cs.slice();
      for(let x=a.length-1;x>0;x--){const y=Math.floor(r()*(x+1));[a[x],a[y]]=[a[y],a[x]]}return a.slice(0,k).map(j=>[j,null])}
    let sc;
    if(method==="multi_rel"){const xi=V[i].x;sc=cs.map(j=>[j,dot(xi,V[j].x)])}
    else{const pi=V[i].p[method];if(!pi)return[];sc=cs.filter(j=>V[j].p[method]).map(j=>[j,1-jsd(pi,V[j].p[method])])}
    return sc.sort((a,b)=>b[1]-a[1]).slice(0,k)}
  function explain(i,j){const a=V[i].x,b=V[j].x;let tot=0;const c=[];
    for(let d=0;d<a.length;d++){const v=a[d]*b[d];if(a[d]>0&&b[d]>0&&v>0){c.push([d,v]);tot+=v}}
    if(tot<=0)return{reasons:[],by_mod:{}};
    c.sort((x,y)=>y[1]-x[1]);const bm={};
    for(const [d,v] of c){const m=C.dims[d][0];bm[m]=(bm[m]||0)+v/tot}
    const by=Object.fromEntries(Object.entries(bm).sort((x,y)=>y[1]-x[1]).map(([k,v])=>[k,Math.round(v*1e3)/1e3]));
    return{reasons:c.slice(0,3).map(([d,v])=>({mod:C.dims[d][0],emo:C.dims[d][1],share:Math.round(v/tot*1e3)/1e3})),by_mod:by}}
  function profile(i){const x=V[i].x;return x.map((v,d)=>[d,v]).sort((a,b)=>b[1]-a[1]).slice(0,3).filter(z=>z[1]>0)
    .map(([d])=>({mod:C.dims[d][0],emo:C.dims[d][1]}))}
  // 印象で探す（辞書による。サーバ版の impression.py と同じ考え方を簡単にしたもの）
  function impParse(text){
    const t=text.normalize("NFKC"),used=new Array(t.length).fill(false),vec=new Array(C.emotions.length).fill(0),matched=[];
    const keys=Object.keys(C.imp_surf).sort((a,b)=>b.length-a.length);
    for(const sk of keys){const k=C.imp_surf[sk];let from=0,p;
      while((p=t.indexOf(sk,from))>=0){from=p+sk.length;if(used.slice(p,p+sk.length).some(x=>x))continue;
        for(let q=p;q<p+sk.length;q++)used[q]=true;
        const after=t.slice(p+sk.length,p+sk.length+5),neg=/^(くない|ない|じゃない|ではない|でない|しない|がない)/.test(after);
        const boost=C.imp_intens.some(w=>t.slice(Math.max(0,p-w.length-1),p).endsWith(w))?1.5:1,f=neg?-0.5:boost;
        for(const [e,w] of Object.entries(C.imp_dict[k]))vec[C.emotions.indexOf(e)]+=w*f;matched.push(k+(neg?"（打ち消し）":""))}}
    const v=vec.map(x=>Math.max(0,x)),tot=v.reduce((a,b)=>a+b,0);return{vec:tot>0?v.map(x=>x/tot):v,matched}}
  function impSearchDemo(text,k){
    const {vec,matched}=impParse(text);const qv=C.dims_raw.map(([m,e])=>vec[C.emotions.indexOf(e)]*((C.weights[m]||{})[e]||0));
    const n=Math.sqrt(qv.reduce((a,b)=>a+b*b,0));if(!n)return{vec,matched,items:[]};
    const sc=[];for(let j=0;j<N;j++){if(V[j].is_new&&false)continue;sc.push([j,dot(V[j].x,qv)/n])}
    sc.sort((a,b)=>b[1]-a[1]);
    const items=sc.slice(0,k).map(([j,s],r)=>{const a=V[j].x;let tot=0;const c=[];
      for(let d=0;d<a.length;d++){const val=a[d]*qv[d];if(val>0){c.push([d,val]);tot+=val}}c.sort((x,y)=>y[1]-x[1]);const bm={};
      for(const [d,val] of c){const m=C.dims[d][0];bm[m]=(bm[m]||0)+val/tot}
      return{...item(j,Math.round(s*1e4)/1e4),rank:r+1,in_pool:true,why:{reasons:c.slice(0,3).map(([d,val])=>({mod:C.dims[d][0],emo:C.dims[d][1],share:val/tot})),by_mod:bm}}});
    return{vec,matched,items}}
  // 推薦の根拠（詳しく）: サーバ版の insights.py の detail を簡単にしたもの（歌詞の言葉は使わない）
  const JAE=C.ja;
  function detail(i,j){
    const zi=V[i].z,zj=V[j].z,xi=V[i].x,xj=V[j].x,W=C.dimw;
    const c=xi.map((a,d)=>a*xj[d]);let tot=0;const pos=[];
    for(let d=0;d<c.length;d++){if(c[d]>0&&zi[d]>0&&zj[d]>0){pos.push(d);tot+=c[d]}}
    pos.sort((a,b)=>c[b]-c[a]);
    const mk=d=>({mod:C.dims[d][0],emo:C.dims[d][1],z_seed:zi[d],z_rec:zj[d]});
    const shared=pos.filter(d=>zi[d]>=0.3&&zj[d]>=0.3).slice(0,4).map(mk);
    let dd=-1,best=0;for(let d=0;d<W.length;d++){const one=(zi[d]>=0.8&&zj[d]<=0.2)||(zj[d]>=0.8&&zi[d]<=0.2);
      const v=one&&W[d]>0.1?Math.abs(zi[d]-zj[d])*W[d]:-1;if(v>best){best=v;dd=d}}
    const diff=dd>=0?mk(dd):null;
    const cs=cands(i),sj=dot(xi,xj);let rank=1;for(const k of cs)if(dot(xi,V[k].x)>sj)rank++;
    const pct=(rank-1)/Math.max(1,cs.length);
    const level=pct<=0.01?"とても近い":pct<=0.05?"近い":pct<=0.2?"やや近い":"あまり近くない";
    const LB={upload_year:["投稿年","年",3],release_year:["リリース年の目安（ISRC）","年",3],tempo:["テンポ","BPM",12],energy:["エネルギー","",0.15],valence:["明るさ（valence）","",0.15]};
    const meta=[];for(const [k,[lab,u,th]] of Object.entries(LB)){const a=V[i].m[k],b=V[j].m[k];if(a!=null&&b!=null){
      const f=x=>u==="年"?`${x.toFixed(0)}年`:u?`${x.toFixed(0)}${u}`:x.toFixed(2);meta.push({label:lab,seed:f(a),rec:f(b),close:Math.abs(a-b)<=th})}}
    let s="";if(shared.length){s+=`どちらの曲も、${shared[0].mod}から「${JAE[shared[0].emo]}」が平均より強いと予測されています。`;
      const more=shared.slice(1,3).map(x=>`${x.mod}の「${JAE[x.emo]}」`);if(more.length)s+=more.join("・")+"も共通しています。"}
    const close=meta.filter(m=>m.close).map(m=>m.label);if(close.length)s+=close.slice(0,2).join("・")+"も近い曲です。";
    if(diff)s+=`一方、${diff.mod}の「${JAE[diff.emo]}」は${diff.z_seed>diff.z_rec?"選んだ曲だけ":"この曲だけ"}が強いと予測されています。`;
    return{level,rank,n_candidates:cs.length,sentence:s||"共通して平均より強い感情は見つかりませんでした（全体的な傾向の近さによる推薦です）。",
      shared,diff,common_words:[],meta,desc_seed:V[i].desc||"",desc_rec:V[j].desc||""}}
  window.DEMO_API=async function(u,o){
    const url=new URL(u,location.href),p=url.pathname.replace(/^.*\/api\//,"/api/");
    if(p==="/api/config")return C;
    if(p==="/api/videos")return V.map((v,j)=>({...item(j),dominant:v.dominant,in_pool:true,rated:false}));
    if(p==="/api/recommend"){const i=POS[url.searchParams.get("vid")];if(i===undefined)throw new Error("unknown video");
      const m=url.searchParams.get("method")||C.main;
      const items=recommend(i,m,C.k).map(([j,s],r)=>({...item(j,s,m),rank:r+1,why:explain(i,j)}));
      const seed=item(i,undefined,m);seed.profile=profile(i);return{seed,items,eval:null}}
    if(p==="/api/impression"){const q=url.searchParams.get("q")||"";const r=impSearchDemo(q,20);
      const vector={};r.vec.forEach((w,i)=>{if(w>0.01)vector[C.emotions[i]]=Math.round(w*1e3)/1e3});
      return{query:q,vector,matched:r.matched,rest:[],items:r.items,message:r.items.length?"":"辞書にある印象の語が見つかりませんでした。例の語を参考に言い換えてみてください"}}
    if(p==="/api/clusters")return C.clusters_data;
    if(p==="/api/explain"){const i=POS[url.searchParams.get("seed")],jj=POS[url.searchParams.get("vid")];if(i===undefined||jj===undefined)throw new Error("unknown video");return detail(i,jj)}
    if(p==="/api/log"||p==="/api/rate")return{ok:true};
    if(p==="/api/jobs")return{jobs:[]};
    throw new Error("デモ版では使えない機能です: "+p)};
})();
