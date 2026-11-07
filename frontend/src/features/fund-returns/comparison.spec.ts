import { describe,it,expect } from 'vitest'
import { sortReturns,sortPoolByDeviation,percent } from './sort'
import type { ReturnRow } from './contracts'

describe('return ranking',()=>{
  it('uses absolute signed deviation by default and puts missing last in either direction',()=>{
    const rows=[['1','-0.30'],['2',null],['3','0'],['4','0.20']].map(([code,deviation_pp])=>({code,deviation_pp})) as ReturnRow[]
    expect(sortReturns(rows,'ABS').map(r=>r.code)).toEqual(['3','4','1','2'])
    expect(sortReturns(rows,'ASC').map(r=>r.code)).toEqual(['1','3','4','2'])
    expect(sortReturns(rows,'DESC').map(r=>r.code)).toEqual(['4','3','1','2'])
    expect(percent('-0.08148086156',true)).toBe('-0.08')
    expect(percent('0',true)).toBe('0.00')
    expect(percent('1.239',true)).toBe('+1.24')
  })
  it('joins pool rows by share code, preserves precise zero and sorts all missing values last',()=>{
    const members=['4','2','5','1','3'].map(share_code=>({share_code}))
    const rows=[['3','0'],['1','-0.30'],['2',null],['4','0.20']].map(([code,deviation_pp])=>({code,deviation_pp})) as ReturnRow[]
    expect(sortPoolByDeviation(members,rows,'ABS').map(r=>r.share_code)).toEqual(['3','4','1','2','5'])
    expect(sortPoolByDeviation(members,rows,'ASC').map(r=>r.share_code)).toEqual(['1','3','4','2','5'])
    expect(sortPoolByDeviation(members,rows,'DESC').map(r=>r.share_code)).toEqual(['4','3','1','2','5'])
    expect(members.map(r=>r.share_code)).toEqual(['4','2','5','1','3'])
  })
})
