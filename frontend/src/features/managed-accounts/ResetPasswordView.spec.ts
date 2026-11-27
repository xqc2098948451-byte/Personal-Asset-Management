import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, it, vi } from 'vitest'
import { createMemoryHistory, RouterView } from 'vue-router'
import { api, ApiClient, ApiError } from '../../api/client'
import { createAppRouter } from '../../router'

const token = 'r'.repeat(43)
const password = 'synthetic-new-password'
enableAutoUnmount(afterEach)

async function setup(path: string) {
  const fetchSession = vi.fn()
  const router = createAppRouter(createMemoryHistory(), new ApiClient(fetchSession))
  await router.push(path)
  const wrapper = mount(RouterView, { global: { plugins: [router] } })
  const submit = async (first = password, last = password) => {
    await wrapper.get('#entry-password').setValue(first)
    await wrapper.get('#entry-confirmation').setValue(last)
    await wrapper.get('form').trigger('submit')
    await flushPromises()
  }
  expect(fetchSession).not.toHaveBeenCalled()
  return { router, wrapper, submit }
}

it('removes the browser fragment before routing a direct reset link', async () => {
  const { href } = window.location
  const state = window.history.state
  const fetchSession = vi.fn()
  window.history.replaceState(null, '', `/reset-password#token=${token}`)
  const router = createAppRouter(undefined, new ApiClient(fetchSession))
  try {
    expect(window.location.hash).toBe('')
    await router.push(window.location.pathname)
    const wrapper = mount(RouterView, { global: { plugins: [router] } })
    expect(wrapper.get('h1').text()).toBe('重置密码')
    expect(wrapper.find('#entry-password').exists()).toBe(true)
    expect(fetchSession).not.toHaveBeenCalled()
  } finally {
    router.options.history.destroy()
    window.history.replaceState(state, '', href)
  }
})

it('validates matching passwords, submits the fragment token and lets the user log in', async () => {
  const request = vi.spyOn(api, 'request').mockResolvedValue({ reset: true })
  const { router, wrapper, submit } = await setup(`/reset-password#token=${token}`)
  expect(router.currentRoute.value.fullPath).toBe('/reset-password')
  await submit(password, `${password}2`)
  expect(wrapper.get('[role="alert"]').text()).toContain('两次输入的密码不同')
  await submit('short', 'short')
  expect(wrapper.get('[role="alert"]').text()).toContain('12 至 1024')
  expect(request).not.toHaveBeenCalled()
  await submit()
  expect(request).toHaveBeenCalledWith('/auth/reset-password/', { method: 'POST', body: { token, password } })
  expect(wrapper.get('[role="status"]').text()).toContain('密码已重置')
  expect(wrapper.find('form').exists()).toBe(false)
  expect(wrapper.get('a[href="/login"]').text()).toBe('前往登录')
  await router.push('/login')
  await router.push('/reset-password')
  expect(wrapper.get('[role="alert"]').text()).toContain('密码重置链接无效或已过期')
})

it('keeps password policy failures retryable and discards an invalid reset token', async () => {
  vi.spyOn(api, 'request').mockRejectedValueOnce(new ApiError(400, 'PASSWORD_POLICY'))
    .mockRejectedValueOnce(new ApiError(400, 'RESET_INVALID'))
  const { wrapper, submit } = await setup(`/reset-password#token=${token}`)
  await submit()
  expect(wrapper.get('[role="alert"]').text()).toContain('与账号相似')
  expect((wrapper.get('#entry-password').element as HTMLInputElement).value).toBe('')
  await submit()
  expect(wrapper.get('[role="alert"]').text()).toContain('密码重置链接无效或已过期')
  expect(wrapper.find('form').exists()).toBe(false)
})

it('keeps the activation endpoint and success flow', async () => {
  const request = vi.spyOn(api, 'request').mockResolvedValue({ activated: true })
  const { router, wrapper, submit } = await setup(`/activate#token=${token}`)
  expect(router.currentRoute.value.fullPath).toBe('/activate')
  expect(wrapper.get('h1').text()).toBe('激活账号')
  await submit()
  expect(request).toHaveBeenCalledWith('/auth/activate/', { method: 'POST', body: { token, password } })
  expect(wrapper.get('[role="status"]').text()).toContain('账号已激活')
})
