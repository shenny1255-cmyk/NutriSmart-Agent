import test from 'node:test';
import assert from 'node:assert/strict';
import { vnClock, nextPlannedMeal, summaryTarget, remainingEnergy, isSyncedSteps, hasRunningPlan } from '../src/lib/dailyOverview.js';
const date = '2026-12-04';
const clock = { date, minute: 660 };
const days = Array.from({length: 30}, (_, i) => ({meals: [
  {type:'Sáng',name:`Breakfast ${i}`,kcal:400}, {type:'Trưa',name:`Lunch ${i}`,kcal:600}, {type:'Tối',name:`Dinner ${i}`,kcal:600}
]}));
const plan = {id:'p',status:'ACTIVE',blocked:false,start_date:'2026-12-01',end_date:'2026-12-30',
  plan_access:{can_use_current_plan:true,can_generate:true},program:{status:'ACTIVE',started_at:'2026-12-01',planned_end_date:'2026-12-30'},
  current_checkin:{plan_id:'p',status:'OPEN',start_date:'2026-12-01',period_end:'2026-12-10'},
  content:{schedule_version:1,days},daily_progress:[]};
test('no recommendation without an eligible active plan', () => {
  for (const p of [null,{...plan,status:'PENDING_EXPERT_REVIEW'},{...plan,blocked:true},
    {...plan,plan_access:{can_use_current_plan:false,can_generate:true}}, {...plan,program:{...plan.program,status:'COMPLETED'}},
    {...plan,current_checkin:{...plan.current_checkin,status:'SUBMITTED'}}, {...plan,content:null},
    {...plan,current_checkin:{...plan.current_checkin,period_end:'2026-12-03'}}]) assert.equal(nextPlannedMeal(p,clock),null);
});
test('actual day and slot; skip checked meals; no invented fallback', () => {
  assert.equal(nextPlannedMeal(plan,clock).suggestion,'Lunch 3');
  const p={...plan,daily_progress:[{progress_date:date,plan_id:'p',checked_items:['meal:1']}]};
  assert.equal(nextPlannedMeal(p,clock).suggestion,'Dinner 3');
  p.daily_progress[0].checked_items.push('meal:2'); assert.equal(nextPlannedMeal(p,clock),null);
  assert.equal(nextPlannedMeal({...plan,content:{schedule_version:1,days:days.slice(0,2)}},clock),null);
  assert.equal(nextPlannedMeal({...plan,content:{days:days.slice(0,2)}},clock).suggestion,'Lunch 1');
});
test('Vietnam time and remaining kcal use same formula as overview', () => {
  assert.deepEqual(vnClock(new Date('2026-12-03T17:30:00Z')),{date,minute:30});
  assert.equal(summaryTarget([{day:date,daily_calorie_target:1800}],date),1800);
  assert.equal(summaryTarget([],date),null);
  assert.equal(remainingEnergy(1800,1200,300),900);
  assert.equal(remainingEnergy(1800,2200,100),-300);
  assert.equal(remainingEnergy(null,1200,300),null);
});
test('mobile step records only; zero-step corrections supported', () => {
  assert.equal(isSyncedSteps({source_type:'MOBILE',steps:7500}),true);
  assert.equal(isSyncedSteps({source_type:'MOBILE',steps:0}),true);
  assert.equal(isSyncedSteps({source_type:'MANUAL',steps:7500}),false);
});
test('finished or stopped-early plan counts as no running plan', () => {
  assert.equal(hasRunningPlan(plan), true);
  assert.equal(hasRunningPlan({status:'PENDING_EXPERT_REVIEW',program:null}), true);
  assert.equal(hasRunningPlan({...plan,blocked:true,program:null}), true);
  for (const p of [null, {...plan,status:'COMPLETED'}, {status:'COMPLETED',program:null},
    {...plan,status:'COMPLETED',program:{status:'CLOSED'}}, {...plan,program:{status:'COMPLETED'}}]) assert.equal(hasRunningPlan(p), false);
});
