import {test,expect} from '@playwright/test'

test('ask for a historical fact and inspect its source',async ({page,request})=>{
  const seed=await request.post('http://127.0.0.1:8101/api/ingest',{data:{
    text:'Server Birch uses SQLite in production.',effective_from:'2025-02-01',
    source:{title:'Synthetic timeline note',kind:'log'}}})
  expect(seed.ok()).toBeTruthy()
  await page.goto('/')
  await page.getByRole('button',{name:'Ask MemoryMesh'}).click()
  await page.getByLabel('Question',{exact:true}).fill('Which database did Server Birch use in February 2025?')
  await page.locator('form').getByRole('button',{name:'Ask MemoryMesh',exact:true}).click()
  await expect(page.getByText('Synthetic timeline note',{exact:true})).toBeVisible()
  await expect(page.getByText('Active',{exact:true})).toBeVisible()
})
