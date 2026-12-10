<script setup>
import {computed, nextTick, onMounted, ref, watch} from 'vue'
import {useRoute, useRouter} from 'vue-router'
import {
  Activity, ArrowLeft, ArrowRight, Box, ChevronDown, ChevronLeft, ChevronRight,
  Cpu, Eye, EyeOff, FileText, FolderKanban, Grid2X2, KeyRound, Layers3, LayoutDashboard,
  List, LogIn, LogOut, Mail, Menu, PanelLeftClose, PanelLeftOpen, Plus, Search, Settings2, ShieldCheck, Sparkles, Users, Workflow, X
} from 'lucide-vue-next'

const router = useRouter()
const route = useRoute()
const user = ref(null)
const starting = ref(true)
const payload = ref(null)
const loading = ref(false)
const error = ref('')
const notice = ref('')
const q = ref('')
const filter = ref('')
const page = ref(1)
const since = ref('')
const until = ref('')
const projectType = ref('')
const appliedLogFilters = ref({})
const loadError = ref('')
const view = ref('grid')
const mobile = ref(false)
const sidebarCollapsed = ref(false)
const openGroups = ref(new Set())

function toggleGroup(label) {
  const groups = openGroups.value
  if (groups.has(label)) groups.delete(label)
  else groups.add(label)
}
const dialog = ref(null)
const dialogElement = ref()
const form = ref({})
const formError = ref('')
const saving = ref(false)
const showPassword = ref(false)
const auth = ref({})
const authModes = {
  login:['欢迎回来', '登录 TestAgent，进入你的质量工作台。', '登录'],
  register:['创建账号', '注册后，由平台管理员启用你的账号。', '提交注册'],
  forgot:['找回密码', '输入账号邮箱以接收密码重置链接。', '发送重置链接'],
  reset:['设置新密码', '请输入至少 10 个字符的新密码。', '更新密码']
}
const nav = [
  {label:'项目管理', icon:FolderKanban, items:[['/projects', '项目列表', FolderKanban]]},
  {label:'模型管理', icon:Cpu, items:[['/models', '模型中心', Cpu, 'ai.manage'], ['/mcp', 'MCP 服务', Workflow, 'ai.manage'],
    ['/skills', 'Skills', Layers3, 'ai.manage'], ['/profiles', '模型角色', Sparkles, 'ai.manage']]},
  {label:'系统管理', icon:Settings2, items:[['/users', '用户管理', Users, '*'], ['/roles', '权限管理', ShieldCheck, '*']]},
  {label:'日志管理', icon:FileText, items:[['/login-log', '登录日志', LogIn, 'audit.read'], ['/operation-log', '操作日志', FileText, 'audit.read']]}
]
const content = {
  '/projects':['项目列表', '新建项目'],
  '/models':['模型中心', '添加模型'],
  '/mcp':['MCP 服务', '添加服务'],
  '/skills':['Skills', '新建 Skill'],
  '/profiles':['模型角色', '新建角色'],
  '/users':['用户管理'],
  '/roles':['权限管理', '新建权限角色'],
  '/login-log':['登录日志'],
  '/operation-log':['操作日志']
}
const statuses = ['未开始', '进行中', '已完成', '已归档']
const types = ['Web', 'API', 'App', '其他']
const configKinds = ['models','mcp','skills','profiles']
const allows = permission => !permission || user.value?.permissions.includes('*') || user.value?.permissions.includes(permission)
const visibleNav = computed(() => nav.map(group => ({...group, items:group.items.filter(item => allows(item[3]))})).filter(group => group.items.length))
const key = computed(() => route.path.slice(1))
const mode = computed(() => authModes[key.value] ? key.value : '')
const isConfig = computed(() => configKinds.includes(key.value))
const isLog = computed(() => ['login-log','operation-log'].includes(key.value))
const isProject = computed(() => Boolean(route.params.id))
const activePath = computed(() => isProject.value ? '/projects' : route.path)
const activeGroup = computed(() => visibleNav.value.find(group =>
  group.items.some(([path]) => path === activePath.value))?.label)
watch(activeGroup, label => {
  if (label) openGroups.value.add(label)
}, {immediate:true})
const title = computed(() => isProject.value ? '项目工作台' : content[route.path]?.[0] || '仪表盘')
const projectCounts = computed(() => {
  const list = route.path === '/projects' && Array.isArray(payload.value) ? payload.value : []
  return [['', '全部项目', list.length], ...statuses.map(status =>
    [status, status, list.filter(item => item.status === status).length])]
})
const project = computed(() => isProject.value ? payload.value : null)
const actionLabel = computed(() => {
  if (route.path === '/projects' && !allows('project.create')) return ''
  return content[route.path]?.[1] || ''
})
const emptyLabels = {
  projects:'暂无项目', models:'暂无模型配置', mcp:'暂无 MCP 服务', skills:'暂无 Skill',
  profiles:'暂无模型角色', users:'暂无用户', roles:'暂无权限角色',
  'login-log':'暂无登录记录', 'operation-log':'暂无操作记录'
}
const hasFilters = computed(() => Boolean(q.value.trim() || filter.value || projectType.value || since.value || until.value))
const resultFiltered = computed(() => isLog.value ? Object.values(appliedLogFilters.value).some(Boolean) : hasFilters.value)
const listTotal = computed(() => isLog.value ? payload.value?.total || 0 : records.value.length)
const listHasEntries = computed(() => Boolean(Array.isArray(payload.value) ? payload.value.length : payload.value?.items?.length))
const showToolbar = computed(() => isLog.value || listHasEntries.value || hasFilters.value)
const records = computed(() => {
  if (loading.value || !payload.value || isProject.value || route.path === '/') return []
  const data = Array.isArray(payload.value) ? payload.value : payload.value.items || []
  if (isLog.value) return data
  const term = q.value.trim().toLowerCase()
  return data.filter(item => [item.name,item.description,item.owner_name,item.username,item.email,item.details?.model,item.details?.description,item.details?.endpoint,item.details?.version,item.details?.prompt]
    .some(value => String(value || '').toLowerCase().includes(term))
    && (!projectType.value || item.type === projectType.value)
    && (!filter.value || item.status === filter.value || String(item.active ?? item.enabled) === filter.value))
})
const pageCount = computed(() => Math.max(1, Math.ceil(listTotal.value / 10)))
const visibleRecords = computed(() => isLog.value ? records.value : records.value.slice((page.value - 1) * 10, page.value * 10))
const date = seconds => new Intl.DateTimeFormat('zh-CN', {dateStyle:'medium',timeStyle:'short'}).format(seconds * 1000)
const people = ref([])
const roleOptions = ref([])
const modelOptions = ref([])
const mcpOptions = ref([])
const skillOptions = ref([])
let loadVersion = 0

async function api(path, method = 'GET', data) {
  const response = await fetch('/api' + path, {
    method, credentials:'same-origin',
    ...(data === undefined ? {} : {headers:{'Content-Type':'application/json'}, body:JSON.stringify(data)})
  })
  const result = await response.json()
  if (!response.ok) {
    if (response.status === 401 && !mode.value) {
      user.value = null
      router.replace('/login')
    }
    const detail = Array.isArray(result.detail) ? result.detail.map(item => item.loc.slice(1).join('.') + ' ' + item.msg).join('；') : result.detail
    throw new Error(detail || '请求失败，请重试')
  }
  return result
}

async function load() {
  if (!user.value || mode.value) return
  const requestVersion = ++loadVersion
  loading.value = true
  loadError.value = ''
  try {
    let result
    if (route.path === '/') result = await api('/overview')
    else if (isConfig.value) result = await api('/config/' + key.value)
    else if (isLog.value) {
      const values = new URLSearchParams({...appliedLogFilters.value, page:page.value})
      result = await api('/logs/' + (key.value === 'login-log' ? 'login' : 'operations') + '?' + values)
    } else result = await api(route.path)
    if (requestVersion === loadVersion) payload.value = result
  } catch (problem) {
    if (requestVersion === loadVersion) loadError.value = problem.message
  } finally {
    if (requestVersion === loadVersion) loading.value = false
  }
}

watch(() => route.path, () => {
  loadVersion += 1
  payload.value = null
  loading.value = false
  q.value = ''
  filter.value = ''
  since.value = ''
  until.value = ''
  projectType.value = ''
  appliedLogFilters.value = {}
  loadError.value = ''
  page.value = 1
  error.value = ''
  notice.value = ''
  auth.value = {}
  showPassword.value = false
  mobile.value = false
  closeDialog()
  if (!starting.value && !mode.value && !user.value) router.replace('/login')
  else load()
})

watch(notice, (message, _, onCleanup) => {
  if (!message || mode.value) return
  const timeout = window.setTimeout(() => { notice.value = '' }, 3500)
  onCleanup(() => window.clearTimeout(timeout))
})

watch([q, filter, projectType], () => {
  if (!isLog.value) page.value = 1
})

onMounted(async () => {
  await router.isReady()
  if (key.value === 'reset' && route.hash) {
    auth.value.token = new URLSearchParams(route.hash.slice(1)).get('token')
    window.history.replaceState(window.history.state, '', route.path)
  }
  if (!mode.value) {
    try {
      user.value = await api('/auth/me')
      await load()
    } catch (problem) {
      error.value = problem.message
    }
  }
  starting.value = false
})

async function submitAuth() {
  error.value = ''
  notice.value = ''
  const selectedMode = mode.value
  saving.value = true
  try {
    const result = await api('/auth/' + selectedMode, 'POST', auth.value)
    if (selectedMode === 'login') {
      user.value = await api('/auth/me')
      await router.replace('/')
    } else if (selectedMode === 'reset') {
      await router.replace('/login')
      notice.value = result.message
    } else notice.value = result.message
  } catch (problem) {
    error.value = problem.message
  } finally {
    saving.value = false
  }
}

async function logout() {
  try {
    await api('/auth/logout','POST')
    user.value = null
    await router.replace('/login')
  } catch (problem) {
    error.value = problem.message
  }
}

function search() {
  page.value = 1
  if (isLog.value) {
    const filters = {q:q.value.trim()}
    if (filter.value) filters.success = filter.value
    if (since.value) filters.since = Math.floor(new Date(since.value + 'T00:00:00').getTime() / 1000)
    if (until.value) {
      const end = new Date(until.value + 'T00:00:00')
      end.setDate(end.getDate() + 1)
      filters.before = Math.floor(end.getTime() / 1000)
    }
    appliedLogFilters.value = filters
    load()
  }
}

function clearFilters() {
  q.value = ''
  filter.value = ''
  since.value = ''
  until.value = ''
  projectType.value = ''
  search()
}

function changePage(step) {
  page.value += step
  if (isLog.value) load()
}

async function openEditor(item) {
  error.value = ''
  formError.value = ''
  try {
    if (route.path.startsWith('/projects')) {
      people.value = await api('/people')
      const record = item && !isProject.value ? await api('/projects/' + item.id) : item
      if (record) people.value.push(...record.members.filter(person => !person.active).map(person => ({...person, name:person.name + '（停用）'})))
      form.value = record ? {...record, member_ids:[...record.member_ids]} : {
        name:'', type:'Web', description:'', status:'未开始', owner_id:user.value.id, member_ids:[]
      }
    } else if (key.value === 'users') {
      roleOptions.value = (await api('/roles')).items.filter(role => !role.permissions.includes('*'))
      form.value = {...item}
    } else if (key.value === 'roles') {
      form.value = item ? {...item, permissions:[...item.permissions]} : {name:'', permissions:[]}
    } else {
      if (key.value === 'profiles') {
        [modelOptions.value, mcpOptions.value, skillOptions.value] = await Promise.all(configKinds.slice(0,3).map(kind => api('/config/' + kind)))
      }
      const defaults = {
        models:{protocol:'OpenAI 兼容', endpoint:'', model:'', secret_ref:''},
        mcp:{transport:'Streamable HTTP', endpoint:'', description:''},
        skills:{version:'1.0.0', description:''},
        profiles:{model_id:null, prompt:'', mcp_ids:[], skill_ids:[]}
      }
      form.value = item ? {name:item.name, enabled:item.enabled, ...item.details} : {name:'', enabled:true, ...defaults[key.value]}
    }
    dialog.value = {id:item?.id, title:item ? '编辑' + (isProject.value ? '项目' : title.value) : content[route.path][1]}
    await nextTick()
    dialogElement.value?.showModal()
  } catch (problem) {
    error.value = problem.message
  }
}

function showLog(item) {
  dialog.value = {title:'日志详情', log:item}
  nextTick(() => dialogElement.value?.showModal())
}

function closeDialog() {
  dialogElement.value?.close()
  dialog.value = null
}

async function save() {
  saving.value = true
  formError.value = ''
  try {
    const base = isConfig.value ? '/config/' + key.value : route.path.startsWith('/projects') ? '/projects' : route.path
    const id = dialog.value.id
    await api(id ? base + '/' + id : base, id ? 'PUT' : 'POST', form.value)
    closeDialog()
    notice.value = '已保存'
    await load()
  } catch (problem) {
    formError.value = problem.message
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <div v-if="starting" class="boot"><span class="logo"><Layers3 :size="21"/></span> 正在加载 TestAgent</div>
  <main v-else-if="mode || !user" class="auth-layout">
    <div class="auth-card">
    <section class="brand-panel">
      <div class="brand-header"><span class="logo"><Layers3 :size="24"/></span><span>TestAgent</span></div>
      <div class="brand-copy">
        <h1>AI 测试平台</h1>
        <p>在一个工作台中管理测试项目、团队协作与 AI 配置。</p>
      </div>
      <ul class="brand-features">
        <li><FolderKanban :size="18"/><div><strong>项目工作台</strong><span>集中管理项目、负责人和协作成员</span></div></li>
        <li><Cpu :size="18"/><div><strong>AI 配置中心</strong><span>统一管理模型、MCP 和 Skills</span></div></li>
        <li><ShieldCheck :size="18"/><div><strong>权限与审计</strong><span>分配访问权限，追踪关键操作</span></div></li>
      </ul>
    </section>
    <section class="auth-panel">
      <div class="mobile-brand"><span class="logo"><Layers3 :size="18"/></span> TestAgent</div>
      <form class="auth-form" @submit.prevent="submitAuth">
        <h2>{{ authModes[mode || 'login'][0] }}</h2>
        <p class="muted">{{ authModes[mode || 'login'][1] }}</p>
        <p v-if="error" class="alert error" role="alert">{{ error }}</p>
        <p v-if="notice" class="alert" role="status">{{ notice }}</p>
        <label v-if="mode === 'register'">姓名<input v-model.trim="auth.name" placeholder="请输入姓名" required maxlength="100" autocomplete="name"/></label>
        <label v-if="mode === 'login' || mode === 'register'">用户名
          <span class="input-icon"><Users :size="17"/><input v-model.trim="auth.username" required minlength="3" maxlength="32" autocomplete="username" placeholder="请输入用户名"/></span>
          <small v-if="mode === 'register'" class="muted">3–32 个字符，可用字母、数字、下划线、点和连字符。</small>
        </label>
        <label v-if="mode === 'register' || mode === 'forgot'">邮箱
          <span class="input-icon"><Mail :size="17"/><input v-model.trim="auth.email" required type="email" autocomplete="email" placeholder="name@company.com"/></span>
        </label>
        <label v-if="mode !== 'forgot'">密码
          <span class="input-icon"><KeyRound :size="17"/><input v-model="auth.password" :type="showPassword ? 'text' : 'password'" :minlength="mode === 'login' ? 1 : 10" maxlength="128" required :autocomplete="mode === 'login' ? 'current-password' : 'new-password'" placeholder="请输入密码"/>
            <button type="button" class="icon-button" :aria-label="showPassword ? '隐藏密码' : '显示密码'" @click="showPassword = !showPassword"><EyeOff v-if="showPassword" :size="17"/><Eye v-else :size="17"/></button>
          </span>
        </label>
        <div v-if="mode === 'login'" class="auth-options"><label class="check"><input v-model="auth.remember" type="checkbox"/>保持登录</label><RouterLink to="/forgot">忘记密码？</RouterLink></div>
        <p v-if="mode === 'reset' && !auth.token" class="alert error">请从重置邮件打开完整链接。</p>
        <button class="primary auth-submit" :disabled="saving || (mode === 'reset' && !auth.token)">{{ saving ? '处理中…' : authModes[mode || 'login'][2] }} <ArrowRight :size="18"/></button>
        <div class="auth-switch" v-if="mode === 'login'">还没有账号？ <RouterLink to="/register">立即注册</RouterLink></div>
        <div class="auth-switch" v-else><RouterLink to="/login"><ArrowLeft :size="14"/> 返回登录</RouterLink></div>
      </form>
    </section>
    </div>
    <footer class="auth-bottom">© {{ new Date().getFullYear() }} TestAgent</footer>
  </main>

  <div v-else class="workspace-layout" :class="{'sidebar-collapsed':sidebarCollapsed}">
    <aside id="workspace-sidebar" class="sidebar" :class="{open:mobile}">
      <div class="sidebar-header">
        <RouterLink class="brand-header" to="/" aria-label="TestAgent 概览"><span class="logo"><Layers3 :size="21"/></span><span class="sidebar-label">TestAgent</span></RouterLink>
        <button class="icon-button desktop-menu-button" :aria-label="sidebarCollapsed ? '展开侧栏' : '收起侧栏'"
          :title="sidebarCollapsed ? '展开侧栏' : '收起侧栏'" :aria-expanded="!sidebarCollapsed" aria-controls="workspace-sidebar" @click="sidebarCollapsed=!sidebarCollapsed">
          <PanelLeftOpen v-if="sidebarCollapsed" :size="19"/><PanelLeftClose v-else :size="19"/>
        </button>
      </div>
      <nav aria-label="主导航">
        <RouterLink class="nav-root" to="/" :class="{active:route.path === '/'}" aria-label="仪表盘" title="仪表盘" @click="mobile=false">
          <LayoutDashboard :size="16"/><span class="sidebar-label">仪表盘</span>
        </RouterLink>
        <section v-for="(group,index) in visibleNav" :key="group.label" class="nav-group">
          <button type="button" class="nav-heading" :class="{'has-current':activeGroup===group.label}"
            :aria-expanded="openGroups.has(group.label)"
            :aria-controls="'nav-group-'+index" @click="toggleGroup(group.label)">
            <component :is="group.icon" :size="16"/><span>{{ group.label }}</span><ChevronDown class="nav-chevron" :size="14"/>
          </button>
          <div :id="'nav-group-'+index" class="nav-items" :class="{'group-closed':!openGroups.has(group.label)}">
            <RouterLink v-for="[path,label,Icon] in group.items" :key="path" :to="path" :aria-label="label" :title="label"
              class="nav-child" :class="{active:activePath===path}" @click="mobile=false">
              <component :is="Icon" :size="17"/><span class="sidebar-label">{{ label }}</span>
            </RouterLink>
          </div>
        </section>
      </nav>
      <div class="sidebar-foot"><span class="avatar">{{ user.name.slice(0,1) }}</span><div><strong>{{ user.name }}</strong><small :title="user.username">{{ user.username }}</small></div><button class="icon-button" aria-label="退出登录" title="退出登录" @click="logout"><LogOut :size="17"/></button></div>
    </aside>
    <button v-if="mobile" class="mobile-overlay" aria-label="关闭菜单" @click="mobile=false"></button>
    <div class="workspace-main">
      <header class="topbar">
        <button class="icon-button menu-button" :aria-label="mobile ? '关闭菜单' : '打开菜单'" :aria-expanded="mobile" aria-controls="workspace-sidebar" @click="mobile=!mobile"><Menu :size="20"/></button>

      </header>
      <main class="workspace-content" :aria-label="title">
        <p v-if="error" class="alert error" role="alert">{{ error }}</p>
        <p v-if="loadError" class="alert error" role="alert">{{ loadError }} <button class="text-button" @click="load">重试</button></p>
        <p v-if="notice" class="workspace-notice" role="status">{{ notice }}</p>
        <template v-if="route.path === '/'">
          <div class="page-heading overview-heading">
            <h1>你好，{{ user.name }}</h1>
          </div>
          <p v-if="loading" class="muted">正在加载概览…</p>
          <template v-if="payload && !loadError">
            <div class="metrics">
              <article v-for="[label,value,Icon] in [['可见项目',payload.projects,FolderKanban],['进行中',payload.active_projects,Activity],['已配置模型',payload.models,Cpu],['已启用用户',payload.members,Users]].filter(item=>item[1] !== null)" :key="label"><span class="tile-icon"><component :is="Icon" :size="20"/></span><div><small>{{ label }}</small><strong>{{ value }}</strong></div></article>
            </div>
            <div class="dashboard-grid">
              <section class="surface dash-panel"><div class="section-head"><h2>最近项目</h2><RouterLink to="/projects">查看全部 <ChevronRight :size="14"/></RouterLink></div>
                <p v-if="!payload.recent_projects.length" class="summary-empty muted">暂时没有可访问的项目。</p>
                <RouterLink v-for="item in payload.recent_projects" :key="item.id" class="activity-row" :to="'/projects/'+item.id"><span class="tile-icon"><FolderKanban :size="17"/></span><div><strong>{{ item.name }}</strong><small>{{ item.type }} · {{ item.owner_name }}</small></div><span class="pill" :data-status="item.status">{{ item.status }}</span></RouterLink>
              </section>
              <section v-if="allows('audit.read')" class="surface dash-panel"><div class="section-head"><h2>最近操作</h2><RouterLink to="/operation-log">查看日志 <ChevronRight :size="14"/></RouterLink></div>
                <p v-if="!payload.activity.length" class="summary-empty muted">暂无操作记录。</p>
                <div v-for="item in payload.activity" :key="item.id" class="activity-row"><span class="tile-icon"><Activity :size="17"/></span><div><strong>{{ item.action }}</strong><small>{{ item.target || item.actor }}</small></div><small>{{ date(item.created) }}</small></div>
              </section>
            </div>
          </template>
        </template>
        <template v-else-if="isProject">
          <RouterLink class="back-link" to="/projects"><ArrowLeft :size="16"/> 返回项目列表</RouterLink>
          <p v-if="loading" class="muted">正在加载项目…</p>
          <template v-if="project && !loadError">
            <div class="page-heading"><h1>{{ project.name }}</h1><button v-if="allows('*') || project.owner_id === user.id" class="primary" @click="openEditor(project)"><Settings2 :size="17"/> 编辑项目</button></div>
            <div class="project-detail-grid">
              <section class="surface dash-panel" aria-labelledby="project-overview-heading">
                <div class="section-head"><h2 id="project-overview-heading">项目概况</h2></div>
                <dl class="details"><dt>项目说明</dt><dd>{{ project.description || '暂无' }}</dd><dt>状态</dt><dd><span class="pill" :data-status="project.status">{{ project.status }}</span></dd><dt>类型</dt><dd>{{ project.type }}</dd><dt>负责人</dt><dd>{{ project.owner_name }}</dd><dt>创建时间</dt><dd>{{ date(project.created) }}</dd></dl>
              </section>
              <section class="surface dash-panel" aria-labelledby="project-members-heading">
                <div class="section-head"><h2 id="project-members-heading">项目成员</h2><small>{{ project.members.length + 1 }} 人</small></div>
                <ul class="member-list">
                  <li><strong>{{ project.owner_name }}</strong><span>负责人</span></li>
                  <li v-for="person in project.members" :key="person.id"><strong>{{ person.name }}</strong><span>{{ person.active ? '协作成员' : '已停用' }}</span></li>
                </ul>
              </section>
            </div>
          </template>
        </template>
        <template v-else-if="content[route.path]">
          <div v-if="route.path==='/projects' && listHasEntries && !loadError" class="project-filters" role="group" aria-label="项目状态">
            <button v-for="[value,label,count] in projectCounts" :key="label" :aria-pressed="filter===value" @click="filter=value">
              {{ label }} <strong>{{ count }}</strong>
            </button>
          </div>
          <section v-if="!loadError" class="catalog" :aria-label="title+'列表'">
            <form v-if="showToolbar" class="toolbar" @submit.prevent="search">
              <label class="search-box"><Search :size="17"/><input v-model="q" aria-label="搜索关键词" :placeholder="isLog ? '搜索事件或操作人' : route.path==='/projects' ? '搜索项目名称或负责人' : '搜索关键词'"/></label>
              <select v-if="isConfig || isLog || key === 'users'" v-model="filter" aria-label="按状态筛选" @change="search">
                <option value="">全部状态</option>
                <option value="true">{{ isLog ? '成功' : '已启用' }}</option><option value="false">{{ isLog ? '失败' : '未启用' }}</option>
              </select>
              <select v-if="route.path==='/projects'" v-model="projectType" aria-label="项目类型">
                <option value="">全部类型</option><option v-for="type in types" :key="type">{{ type }}</option>
              </select>
              <div v-if="isLog" class="date-range">
                <label>起始<input v-model="since" class="date-filter" type="date" aria-label="起始日期" :max="until || undefined"/></label>
                <label>截止<input v-model="until" class="date-filter" type="date" aria-label="截止日期" :min="since || undefined"/></label>
              </div>
              <button v-if="isLog" class="primary">查询</button>
              <button v-if="q || filter || since || until || projectType" type="button" class="secondary" @click="clearFilters">重置</button>
              <div v-if="route.path === '/projects' && listHasEntries" class="switch-view"><button type="button" class="icon-button" :class="{selected:view==='grid'}" :aria-pressed="view==='grid'" aria-label="卡片视图" @click="view='grid'"><Grid2X2 :size="17"/></button><button type="button" class="icon-button" :class="{selected:view==='list'}" :aria-pressed="view==='list'" aria-label="表格视图" @click="view='list'"><List :size="19"/></button></div>
              <button v-if="actionLabel" type="button" class="primary list-action" @click="openEditor()"><Plus :size="17"/> {{ actionLabel }}</button>
            </form>
            <p v-if="loading" class="list-state" role="status">正在加载…</p>
            <div v-else-if="payload && !visibleRecords.length" class="list-state">
              <Box :size="21" aria-hidden="true"/>
              <strong>{{ resultFiltered ? '没有匹配的记录' : emptyLabels[key] }}</strong>
              <button v-if="!showToolbar && actionLabel" type="button" class="primary" @click="openEditor()"><Plus :size="17"/> {{ actionLabel }}</button>
            </div>
            <div v-else-if="payload && ((isConfig && key!=='models') || (route.path === '/projects' && view === 'grid'))" class="cards">
              <article v-for="item in visibleRecords" :key="item.id" class="resource">
                <div class="resource-top"><span class="tile-icon"><component :is="isConfig ? nav[1].items.find(entry=>entry[0]===route.path)[2] : FolderKanban" :size="20"/></span><span class="pill" :data-status="item.status || (item.enabled ? '已启用' : '未启用')">{{ item.status || (item.enabled ? '已启用' : '未启用') }}</span></div>
                <h2>{{ item.name }}</h2><p>{{ item.description || item.details?.description || item.details?.model || item.details?.endpoint || (key==='profiles' ? item.details.prompt : '暂无项目说明') }}</p>
                <footer><small>{{ key==='profiles' ? `${item.details.mcp_ids.length} 个 MCP · ${item.details.skill_ids.length} 个 Skill` : item.type || item.details?.transport || item.details?.version }}<template v-if="item.owner_name"> · {{ item.owner_name }}</template></small>
                  <button v-if="isConfig" class="text-button" @click="openEditor(item)">编辑 <ChevronRight :size="14"/></button>
                  <RouterLink v-else :to="'/projects/'+item.id">进入项目 <ChevronRight :size="14"/></RouterLink>
                </footer>
              </article>
            </div>
            <div v-else-if="payload" class="table-wrap">
              <table v-if="isLog"><thead><tr><th>事件</th><th>操作人</th><th>{{ key==='login-log' ? '来源 IP' : '操作目标' }}</th><th>结果</th><th>时间</th><th>操作</th></tr></thead><tbody><tr v-for="item in visibleRecords" :key="item.id"><td>{{ item.action }}</td><td>{{ item.actor }}</td><td>{{ (key==='login-log' ? item.ip : item.target) || '—' }}</td><td><span class="pill" :data-status="item.success ? '已启用' : '失败'">{{ item.success ? '成功' : '失败' }}</span></td><td>{{ date(item.created) }}</td><td><button class="text-button" @click="showLog(item)">详情</button></td></tr></tbody></table>
              <table v-else-if="key==='users'"><thead><tr><th>姓名</th><th>用户名</th><th>邮箱</th><th>权限角色</th><th>状态</th><th>操作</th></tr></thead><tbody><tr v-for="item in visibleRecords" :key="item.id"><td>{{ item.name }}</td><td>{{ item.username }}</td><td>{{ item.email }}</td><td>{{ item.role_name || "基础访问" }}</td><td><span class="pill" :data-status="item.active ? '已启用' : '未启用'">{{ item.active ? '已启用' : '待启用 / 停用' }}</span></td><td><button v-if="!item.protected" class="text-button" @click="openEditor(item)">编辑</button><span v-else class="muted">部署管理</span></td></tr></tbody></table>
              <table v-else-if="key==='roles'"><thead><tr><th>角色</th><th>权限</th><th>操作</th></tr></thead><tbody><tr v-for="item in visibleRecords" :key="item.id"><td>{{ item.name }}</td><td>{{ item.permissions.includes('*') ? '所有权限' : item.permissions.map(code=>payload.permissions[code]).join('、') || '基础访问' }}</td><td><button v-if="!item.permissions.includes('*')" class="text-button" @click="openEditor(item)">编辑</button><span v-else class="muted">内置</span></td></tr></tbody></table>
              <table v-else-if="key==='models'">
                <thead><tr><th>配置名称</th><th>模型标识</th><th>协议</th><th>服务地址</th><th>状态</th><th>操作</th></tr></thead>
                <tbody><tr v-for="item in visibleRecords" :key="item.id">
                  <td><strong>{{ item.name }}</strong></td><td>{{ item.details.model }}</td><td>{{ item.details.protocol }}</td>
                  <td class="endpoint-cell">{{ item.details.endpoint }}</td>
                  <td><span class="pill" :data-status="item.enabled ? '已启用' : '未启用'">{{ item.enabled ? '已启用' : '未启用' }}</span></td>
                  <td><button class="text-button" @click="openEditor(item)">编辑</button></td>
                </tr></tbody>
              </table>
              <table v-else><thead><tr><th>项目</th><th>类型</th><th>负责人</th><th>状态</th><th>操作</th></tr></thead><tbody><tr v-for="item in visibleRecords" :key="item.id"><td>{{ item.name }}</td><td>{{ item.type }}</td><td>{{ item.owner_name }}</td><td>{{ item.status }}</td><td><RouterLink :to="'/projects/'+item.id">进入项目</RouterLink></td></tr></tbody></table>
            </div>
            <div v-if="!loading && pageCount > 1" class="pagination">
              <span>共 {{ listTotal }} 条</span><button class="icon-button" aria-label="上一页" :disabled="page<=1" @click="changePage(-1)"><ChevronLeft :size="18"/></button><strong>{{ page }} / {{ pageCount }}</strong><button class="icon-button" aria-label="下一页" :disabled="page>=pageCount" @click="changePage(1)"><ChevronRight :size="18"/></button>
            </div>
          </section>
        </template>
      </main>
    </div>

    <dialog ref="dialogElement" class="drawer" aria-labelledby="dialog-title" @cancel.prevent="closeDialog">
      <template v-if="dialog">
        <header><h2 id="dialog-title">{{ dialog.title }}</h2><button class="icon-button" aria-label="关闭" @click="closeDialog"><X :size="22"/></button></header>
        <dl v-if="dialog.log" class="details dialog-content">
          <dt>事件</dt><dd>{{ dialog.log.action }}</dd><dt>操作人</dt><dd>{{ dialog.log.actor }}</dd><dt>目标</dt><dd>{{ dialog.log.target || '—' }}</dd><dt>结果</dt><dd>{{ dialog.log.success ? '成功' : '失败' }}</dd><dt>时间</dt><dd>{{ date(dialog.log.created) }}</dd><dt>来源 IP</dt><dd>{{ dialog.log.ip || '—' }}</dd><dt>用户代理</dt><dd>{{ dialog.log.agent || '—' }}</dd>
        </dl>
        <form v-else class="editor" @submit.prevent="save">
          <div class="dialog-content">
            <p v-if="formError" class="alert error" role="alert">{{ formError }}</p>
            <label>名称<input v-model.trim="form.name" maxlength="100" required autofocus/></label>
            <template v-if="route.path.startsWith('/projects')">
              <div class="field-row"><label>类型<select v-model="form.type" aria-label="类型"><option v-for="type in types" :key="type">{{ type }}</option></select></label><label>状态<select v-model="form.status" aria-label="状态"><option v-for="status in statuses" :key="status">{{ status }}</option></select></label></div>
              <label>项目说明<textarea v-model="form.description" maxlength="1000" rows="4"/></label>
              <label v-if="allows('*') || dialog.id">负责人<select v-model="form.owner_id" required><option v-for="person in people.filter(person=>person.active!==false)" :key="person.id" :value="person.id">{{ person.name }}</option></select></label>
              <fieldset><legend>成员</legend><label v-for="person in people.filter(person=>person.id!==form.owner_id)" :key="person.id" class="check"><input v-model="form.member_ids" type="checkbox" :value="person.id"/>{{ person.name }}</label><span v-if="people.length <= 1" class="muted">暂无其他可选成员</span></fieldset>
            </template>
            <template v-if="key==='users'">
              <label>用户名<input :value="form.username" disabled/></label>
              <label>邮箱<input :value="form.email" disabled/></label>
              <label>权限角色<select v-model="form.role_id"><option :value="null">基础访问</option><option v-for="role in roleOptions" :key="role.id" :value="role.id">{{ role.name }}</option></select></label>
              <label class="check"><input v-model="form.active" type="checkbox"/>启用账号</label>
            </template>
            <fieldset v-if="key==='roles'"><legend>权限</legend><label v-for="(label,code) in payload.permissions" :key="code" class="check"><input v-model="form.permissions" type="checkbox" :value="code"/>{{ label }}</label></fieldset>
            <template v-if="key==='models'">
              <label>接口协议<select v-model="form.protocol"><option>OpenAI 兼容</option><option>Anthropic 兼容</option></select></label>
              <label>模型标识<input v-model.trim="form.model" maxlength="100" required placeholder="服务提供方的模型名"/></label>
              <label>凭据引用<input v-model.trim="form.secret_ref" pattern="[A-Z][A-Z0-9_]{0,79}" placeholder="例如 MODEL_API_KEY"/><small class="muted">填写环境变量名。凭据值由部署环境管理。</small></label>
            </template>
            <label v-if="key==='mcp'">传输协议<select v-model="form.transport"><option>Streamable HTTP</option><option>SSE</option></select></label>
            <label v-if="key==='models'||key==='mcp'">服务地址<input v-model.trim="form.endpoint" type="url" maxlength="500" required placeholder="https://…"/></label>
            <label v-if="key==='skills'">版本<input v-model.trim="form.version" required maxlength="100"/></label>
            <label v-if="key==='skills'||key==='mcp'">{{ key==='skills' ? '技能说明' : '服务说明' }}<textarea v-model="form.description" :required="key==='skills'" :maxlength="key==='skills' ? 10000 : 1000" rows="5"/></label>
            <template v-if="key==='profiles'">
              <label>绑定模型<select v-model="form.model_id" required><option :value="null" disabled>请选择模型</option><option v-for="model in modelOptions" :key="model.id" :value="model.id">{{ model.name }}{{ model.enabled ? '' : '（停用）' }}</option></select></label>
              <p v-if="!modelOptions.length" class="alert">创建模型角色前，请先<RouterLink to="/models">添加模型</RouterLink>。</p>
              <label>系统提示词<textarea v-model="form.prompt" maxlength="10000" rows="5" required/></label>
              <fieldset><legend>MCP 服务</legend><label v-for="item in mcpOptions" :key="item.id" class="check"><input v-model="form.mcp_ids" type="checkbox" :value="item.id"/>{{ item.name }}</label><span v-if="!mcpOptions.length" class="muted">暂无服务</span></fieldset>
              <fieldset><legend>Skills</legend><label v-for="item in skillOptions" :key="item.id" class="check"><input v-model="form.skill_ids" type="checkbox" :value="item.id"/>{{ item.name }}</label><span v-if="!skillOptions.length" class="muted">暂无技能</span></fieldset>
            </template>
            <label v-if="isConfig" class="check"><input v-model="form.enabled" type="checkbox"/>启用配置</label>
          </div>
          <footer><button type="button" class="secondary" @click="closeDialog">取消</button><button class="primary" :disabled="saving">{{ saving ? '保存中…' : '保存' }}</button></footer>
        </form>
      </template>
    </dialog>
  </div>
</template>
