from common import *
for name in ['cell','expanded']:
 p=BASE/f'experiments/e4_{name}_retiming';valid=[r for r in read(p/'attempts.json') if r.get('executable')]
 chosen=max(valid,key=lambda r:(r['maxima']['processing']+r['maxima']['handling']+r['maxima']['active_jobs'],-r['objective'],r['concurrent_ticks']['processing']+r['concurrent_ticks']['handling']))
 dump(p/'presentation_selection.json',dict(selected=chosen,rule='maximize number of concurrent processing/handling/job categories, then lower Cmax, then longer witness duration; bounded family only, no global optimization claim',prior_selection_preserved='selection.json'))
# Recompute the exact existing P7 selection key; no claim optimize-layout was rerun.
results={}
for group in ['e5_layout','e5_parallel_layout','e5_parallel_layout_v2']:
 rr=read(BASE/'experiments'/group/'results.json');profiles={}
 for profile in ['spatial-reference','spatial-decomposed']:
  eligible=[r for r in rr if r['budget']['profile']==profile and r['status']=='FEASIBLE']
  ranking=sorted([dict(candidate=r['candidate_id'],score=[r['objective'],r['movement']],primary_optimal=r['primary_optimal'],operational_optimal=r['operational_optimal'],evidence=r['evidence']) for r in eligible],key=lambda r:(r['score'],r['candidate']))
  profiles[profile]=dict(ranking=ranking,selected=ranking[0]['candidate'] if ranking else None,scope='exact source search.py [mean Cmax,mean movement],candidate_id rule applied to measured one-scenario evaluator results; optimize/search itself not invoked in this audit experiment')
 results[group]=profiles
dump(BASE/'experiments/layout_ranking.json',results)
# Sidecar provenance adds clear audit origins without rewriting previously validated plans.
manual=[('e1_manual_shift_35','manual_reference.py','e1_decomp_v1','Translate J1 and AMR1 by -35ticks, shorten initial WAIT, extend terminal WAIT.'),('e1_manual_parallel_all','manual_parallel_all.py','e1_manual_shift_35','Add12ticks before J0 PROCESS and later actions; rejected collision retained.'),('e1_manual_parallel_all_v2','manual_parallel_all_v2.py','e1_manual_shift_35','Add12ticks before J0 PROCESS and later actions; original router recalculates AMR0 return with AMR1 reservations.'),('e1_diff_manual_shift_40','manual_differential.py','e1_diff_decomp_v1','Translate J1 and differential AMR1 by -40ticks, retaining TURN segments.'),('e1_diff_manual_all_v1','manual_parallel_differential.py','e1_diff_manual_shift_40','Add14ticks before J0 PROCESS and later actions; recalculate differential AMR0 return with original router.')]
for case,script,source,transformation in manual:
 folder=BASE/'experiments'/case
 dump(folder/'audit_provenance.json',dict(derived=True,original_production_code_snapshot=SNAPSHOT,source_plan=str((BASE/'experiments'/source/'plan.json').relative_to(ROOT)),source_plan_sha256=sha(BASE/'experiments'/source/'plan.json'),instrument=str((BASE/script).relative_to(ROOT)),instrument_sha256=sha(BASE/script),transformation=transformation,plan_sha256=sha(folder/'plan.json'),bundle_sha256=sha(folder/'bundle.json'),scope='audit-only feasible-reference candidate, not output of production scheduler; validity is in saved report'))
print('Presentation choices, measured P7 ranking rule and derived sidecar provenance saved')
