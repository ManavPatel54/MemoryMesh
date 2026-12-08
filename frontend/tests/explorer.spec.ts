import {test,expect} from '@playwright/test'
test('inspect a sourced graph memory',async({page,request})=>{
  const r=await request.post('http://127.0.0.1:8101/api/ingest',{data:{text:'Graph Finch uses SQLite.',source:{title:'Graph test note',kind:'log'}}})
  expect(r.ok()).toBeTruthy()
  await page.goto('/')
  await page.getByRole('button',{name:'Knowledge Graph'}).click()
  await page.getByLabel('Entity',{exact:true}).fill('Graph Finch')
  await page.getByRole('button',{name:'Refresh graph'}).click()
  await page.locator('.react-flow__node').filter({hasText:'SQLite'}).click()
  await expect(page.getByRole('heading',{name:'Supporting sources'})).toBeVisible()
  await expect(page.locator('.explorer-detail blockquote')).toContainText('Graph Finch uses SQLite.')
})
