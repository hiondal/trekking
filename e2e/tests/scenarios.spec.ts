import { test } from '@playwright/test';
import { part1 } from './p1';
import { part2 } from './p2';
import { part3 } from './p3';
import { part4 } from './p4';
import { regressions } from './regressions';

test.describe('회원 TC-01 ~ 09', () => { part1(); });
test.describe('코스 TC-10 ~ 18', () => { part2(); });
test.describe('걷기 TC-19 ~ 31', () => { part3(); });
test.describe('공통 TC-32 ~ 43 · GAP', () => { part4(); });
test.describe('브라우저 회귀 확인', () => { regressions(); });
