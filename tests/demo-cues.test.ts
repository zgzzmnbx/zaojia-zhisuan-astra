import test from 'node:test';
import assert from 'node:assert/strict';
import {routeCue,actionCue,resolveDemoCue,stripCueNotes} from '../03-Src/studio/demo-cues.ts';

test('presenter notes are removed before interpreting Markdown emphasis',()=>{
 assert.equal(stripCueNotes('【现场说明】开场**重点（这里停顿【切页】）**(提醒)\n继续（提示）。'),'开场**重点**\n继续。');
 assert.equal(stripCueNotes('第一行【多行\n提示】\n\n第二行'),'第一行\n\n第二行');
});

test('unmatched and Markdown-escaped punctuation does not suppress following speech',()=>{
 assert.equal(stripCueNotes('单个（括号之后【隐藏】继续说。'),'单个（括号之后继续说。');
 assert.equal(stripCueNotes(String.raw`显示\(原样\)，隐藏(后台备注)。`),String.raw`显示\(原样\)，隐藏。`);
});

test('custom manuscripts and missing route IDs keep a visible valid cue',()=>{
 const entries=[{id:'section-p1',title:'【P1】',text:'开场原话'},{id:'section-p4',title:'【P4】',text:'总结原话'}];
 assert.equal(resolveDemoCue(entries,'intro'),entries[0]);
 assert.equal(resolveDemoCue(entries,'unknown','section-p4'),entries[1]);
 assert.equal(resolveDemoCue(entries,'section-p1','section-p4'),entries[0]);
 assert.equal(resolveDemoCue(entries,'unknown','removed'),entries[0]);
 assert.equal(resolveDemoCue([],'intro'),undefined);
});
test('cue routes distinguish result stages and supported pages',()=>{
 assert.equal(routeCue('welcome'),'intro');
 assert.equal(routeCue('table',false),'empty-table');
 assert.equal(routeCue('table',true),'priced-table');
 assert.equal(routeCue('architecture'),'architecture');
 assert.equal(routeCue('review-progress'),'review-progress');
 assert.equal(routeCue('network'),'knowledge-graph');
 assert.equal(routeCue('unsupported'),undefined);
});
test('action cues cover workflows without inventing a fallback step',()=>{
 assert.equal(actionCue('match'),'matching');
 assert.equal(actionCue('warning'),'warning');
 assert.equal(actionCue('risk-report'),'report-build');
 assert.equal(actionCue('unrelated'),undefined);
});
