import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it } from 'vitest';
import { runSummary } from './fixtures';
import { installApi, renderRoute } from './render';

it('uses readable names and explicitly confirms bulk deletion, excluding active runs', async () => {
  const items = [{...runSummary, run_id:'saved-one'}, {...runSummary,run_id:'active-one',lifecycle:'Running',result_available:false}];
  const detail = (id:string) => ({run_id:id,experiment_name:'浅水协同试验',scenario_name:'五节点场景',edit:{available:false,experiment_draft_id:'draft'},rerun:{available:false}});
  const fetch = installApi({'/runs':{body:items}, '/runs/saved-one/actions':{body:detail('saved-one')},
    '/runs/active-one/actions':{body:detail('active-one')},
    '/environments/authoring-summaries':{body:{[runSummary.environment_asset_id]:{name:'浅水试验环境'}}},
    'POST /runs/delete':{body:{deleted_run_ids:['saved-one']}}});
  renderRoute('/runs');
  await screen.findByRole('heading',{name:'浅水协同试验'});
  expect(screen.queryByText('saved-one')).toBeNull();
  expect(screen.queryByText(runSummary.environment_asset_id)).toBeNull();
  expect(screen.queryByText('Completed')).toBeNull();
  expect(screen.getAllByText('浅水试验环境')).toHaveLength(2);
  await userEvent.click(screen.getByRole('checkbox',{name:'全选筛选结果'}));
  expect(screen.getByText('已选 1 条')).toBeTruthy();
  await userEvent.click(screen.getByRole('button',{name:'删除所选'}));
  const dialog = screen.getByRole('dialog',{name:'确认删除运行记录'});
  await userEvent.click(within(dialog).getByRole('button',{name:'取消'}));
  expect(fetch.mock.calls.some(([,init])=>init?.method==='POST')).toBe(false);
  await userEvent.click(screen.getByRole('button',{name:'清除全部已结束记录'}));
  await userEvent.click(screen.getByRole('button',{name:'确认删除'}));
  expect(await screen.findByText('已删除 1 条运行记录及其结果。')).toBeTruthy();
  const call = fetch.mock.calls.find(([,init])=>init?.method==='POST');
  expect(JSON.parse(String(call?.[1]?.body))).toEqual({run_ids:['saved-one']});
});
