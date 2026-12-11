const E=require('../engine.js'); const S=require('../data/bundle.json'); const C=S.catalogue;
const A={...S.buyers.al.assumptions, revenue_cr:S.buyers.al.turnover_cr, nz_year:2048};
const out={};
for(const co of ['apollo','ceat','mrf']){
  const res=E.resolve(C,S.seed,co,{}); const sc=E.scoreCompany(C,res,{});
  const L=E.scoreCompany(C,res,{mode:'lenient'});
  const path=S.companies.find(c=>c.id===co).pathway; const im=E.impact(A,res,sc.score,path);
  out[co]={strict:+sc.strict.toFixed(1),lenient:+L.lenient.toFixed(1),cov:+sc.coverage.toFixed(2),rating:sc.rating.letter,t1:+sc.tiers[1].strict.toFixed(1),t2:+sc.tiers[2].strict.toFixed(1),t3:+sc.tiers[3].strict.toFixed(1),
    cat1:Math.round(im.cat1),ef:+im.ef.toFixed(2),delivered:+im.delivered.toFixed(2),gaps:E.gaps(C,res).filter(g=>g.c.scored).length,derived:Object.values(res).filter(r=>r.derived).map(r=>r.c.id+'='+r.value).join(' '),conflicts:Object.values(res).filter(r=>r.conflict).map(r=>r.c.id)};
  if(co==='apollo') console.log('impact', JSON.stringify({tyres:im.tyres,tonnes:Math.round(im.tonnes),spendCr:Math.round(im.spendCr),shareRev:+im.spendShareRev.toFixed(3),shareProc:+im.spendShareProc.toFixed(3),delta:+im.delta.toFixed(3),maxSwing:+im.maxSwing.toFixed(3),per1pct:Math.round(im.per1pct),gap35:Math.round(im.gap35)}));
}
console.log(JSON.stringify(out,null,1));
// TOPSIS sanity: textbook example
const v=[[250,16,12,5],[200,16,8,3],[300,32,16,4],[275,32,8,4],[225,16,16,2]]; const s=E.topsis(v,[.25,.25,.25,.25],['c','b','b','b']);
console.log('topsis',s.map(x=>+x.toFixed(3)));
