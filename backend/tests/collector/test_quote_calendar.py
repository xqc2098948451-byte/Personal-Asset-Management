"""Execute the production calendar JS over a deterministic DOM boundary.

Node's built-in VM needs no npm package. Real-browser layout is independently
checked during native acceptance; these tests pin date selection, not CSS.
"""
from datetime import date
import json
import shutil
import subprocess
from types import SimpleNamespace

import pytest

from pam.market.quote_navigation import calendar_control_point

NODE = shutil.which('node')
pytestmark = pytest.mark.skipif(NODE is None, reason='Calendar JavaScript regression requires Node (frontend runtime)')
DOM = r'''
const fs=require('node:fs'),vm=require('node:vm');
const p=JSON.parse(fs.readFileSync(0,'utf8'));
const cells=p.cells.map(c=>({textContent:c.text,className:c.class,
  getBoundingClientRect:()=>({x:32,y:60,width:20,height:18})}));
const frame={getBoundingClientRect:()=>({x:100,y:200,width:p.visible?186:0,height:198}),
  contentDocument:{querySelectorAll:s=>s==='input'?p.inputs.map(value=>({value})):cells}};
const document={querySelectorAll:s=>s==='iframe'?[frame]:[]};
process.stdout.write(JSON.stringify(vm.runInNewContext(p.expression,{document},{timeout:1000})));
'''


def point(inputs, *, year=2026, month=11, day=10, cells=None, visible=True):
    expression=calendar_control_point(SimpleNamespace(day=date(year,month,day),evaluate=lambda value:value))
    payload=dict(expression=expression,inputs=inputs,visible=visible,
                 cells=cells if cells is not None else [dict(text=str(day),**{'class':'Wselday'})])
    result=subprocess.run([NODE,'--eval',DOM],input=json.dumps(payload),text=True,
                          capture_output=True,timeout=5,check=True)
    return json.loads(result.stdout)


@pytest.mark.parametrize('month,name',tuple(enumerate(('一','二','三','四','五','六','七','八','九','十','十一','十二'),1)))
@pytest.mark.parametrize('suffix',('','月'))
def test_selects_exact_chinese_month_header_with_or_without_suffix(month,name,suffix):
    assert point([name+suffix,'2026','12',':','54',':','23'],month=month)==dict(x=142,y=269)


def test_clock_cannot_supply_a_missing_month_match():
    assert point(['十','2026','11',':','11',':','11']) is None


def test_clock_cannot_supply_a_missing_year_match():
    assert point(['十一','2025','2026',':','11']) is None


@pytest.mark.parametrize('inputs',(['11','2026'],['2026年','十一'],['  十一月  ','2026'],['十一','2026年','2027']))
def test_keeps_numeric_month_and_both_observed_header_orders(inputs):
    assert point(inputs)==dict(x=142,y=269)


def test_rejects_ambiguous_or_disabled_day_and_hidden_calendar():
    assert point(['十一','2026'],cells=[{'text':'10','class':'WotherDay'},{'text':'10','class':'WinvalidDay'}]) is None
    assert point(['十一','2026'],cells=[{'text':'10','class':'Wday'},{'text':'10','class':'Wselday'}]) is None
    assert point(['十一','2026'],visible=False) is None


@pytest.mark.parametrize('inputs',(['十三','2026'],['2026','2026','11'],['十一']))
def test_invalid_header_is_not_rescued_by_later_inputs(inputs):
    assert point(inputs) is None
