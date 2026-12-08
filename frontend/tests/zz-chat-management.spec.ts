import {expect,test} from '@playwright/test'

test('manage a transcript and retrieve its fact in another conversation',async({page})=>{
  await page.goto('/')
  await page.getByRole('button',{name:'New conversation',exact:true}).click()
  async function send(message:string){
    await page.getByRole('textbox',{name:'Message',exact:true}).fill(message)
    await page.getByRole('button',{name:'Send message'}).click()
    await expect(page.getByRole('textbox',{name:'Message',exact:true})).toBeEnabled()
  }
  await send('Citrine uses SQLite in production.')
  await expect(page.locator('.chat-message.assistant').last()).toContainText('Citrine')
  page.once('dialog',dialog=>dialog.accept('Citrine deployment'))
  await page.getByRole('button',{name:'Rename',exact:true}).click()
  await expect(page.getByRole('option',{selected:true})).toHaveText('Citrine deployment')
  page.once('dialog',dialog=>dialog.accept())
  await page.getByRole('button',{name:'Delete conversation'}).click()
  await expect(page.locator('.chat-message')).toHaveCount(0)
  await send('Which database does Citrine use in production?')
  await expect(page.locator('.chat-message.assistant').last()).toContainText('SQLite')
})
