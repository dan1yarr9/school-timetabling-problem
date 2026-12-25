import {defineConfig} from '@playwright/test';
const baseURL = process.env.TIMETABLE_TEST_URL || process.env.SCTP_TEST_URL || 'http://127.0.0.1:8000';
export default defineConfig({testDir:'./tests/browser',workers:1,timeout:110000,retries:0,use:{baseURL,viewport:{width:1440,height:1050},trace:'retain-on-failure'},reporter:'list'});
