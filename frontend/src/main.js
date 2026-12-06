import "./style.css";
const rawApiUrl = window.MOMSAFE_API_URL || import.meta.env.VITE_API_BASE_URL || (import.meta.env.DEV ? 'http://localhost:8000' : '');
const API = String(rawApiUrl).trim().replace(/\/$/, '');
const state = { token: localStorage.getItem('momsafe_token'), user: JSON.parse(localStorage.getItem('momsafe_user') || 'null'), page: 'dashboard', busy: false, chat: [], cache: {} };
const $ = (s, root=document) => root.querySelector(s);
const esc = (v='') => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmtDate = v => v ? new Date(v).toLocaleString([], {dateStyle:'medium', timeStyle:'short'}) : '—';
const fmtDay = v => v ? new Date(v).toLocaleDateString([], {dateStyle:'medium'}) : '—';
const money = v => `₹${Number(v || 0).toLocaleString('en-IN')}`;
const notify = (msg, type='ok') => { const el=$('#toast'); if(!el) return; el.textContent=msg; el.className=`toast show ${type}`; setTimeout(()=>el.classList.remove('show'),3600); };
async function api(path, opts={}) {
  if (!API && !import.meta.env.DEV) {
    throw new Error('Backend API URL is not configured (VITE_API_BASE_URL).');
  }
  const headers = new Headers(opts.headers || {});
  if (state.token) headers.set('Authorization', `Bearer ${state.token}`);
  if (opts.body && !(opts.body instanceof FormData) && typeof opts.body !== 'string') { headers.set('Content-Type','application/json'); opts.body=JSON.stringify(opts.body); }
  let res;
  try {
    res = await fetch(`${API}${path}`, {...opts, headers});
  } catch {
    throw new Error('Unable to reach the MomSafe server. Please check your internet connection or try again shortly.');
  }
  if (res.status === 204) return null;
  const ct = (res.headers.get('content-type') || '').toLowerCase();
  if (ct.includes('text/html')) {
    throw new Error('Received HTML instead of API data. Check that VITE_API_BASE_URL points to the deployed FastAPI backend.');
  }
  let data = null;
  if (ct.includes('application/json')) {
    try { data = await res.json(); } catch { data = null; }
  } else {
    data = await res.text();
  }
  if (!res.ok) throw new Error(data?.detail || data?.message || (typeof data === 'string' && data.trim()) || `Request failed (${res.status})`);
  return data;
}
function setSession(data){
 state.token=data.access_token;
 state.user=data.user;
 state.page='dashboard';
 state.chat=[];
 state.reports=null;
 state.nutritionPlan=null;
 state.medReminders=null;
 localStorage.setItem('momsafe_token',state.token);
 localStorage.setItem('momsafe_user',JSON.stringify(state.user));
}
function logout(){
 state.token=null;
 state.user=null;
 state.page='dashboard';
 state.chat=[];
 state.reports=null;
 state.nutritionPlan=null;
 state.medReminders=null;
 localStorage.removeItem('momsafe_token');
 localStorage.removeItem('momsafe_user');
 renderAuth();
}
function icon(name){ const paths={heart:'♥',home:'⌂',file:'▤',calendar:'▦',utensils:'♨',activity:'⌁',watch:'◷',baby:'♡',bell:'♧',users:'♙',settings:'⚙',shield:'✚',chat:'☏',logout:'↪',search:'⌕'}; return paths[name]||'•'; }
function shell(content, active=state.page){
 const role=state.user?.role||'patient';
 const nav= role==='patient' ? [['dashboard','Overview','home'],['reports','Medical reports','file'],['assistant','AI assistant','chat'],['doctors','Find doctors','users'],['appointments','Appointments','calendar'],['nutrition','Food & nutrition','utensils'],['exercise','Exercise & wellness','activity'],['wearables','Smart health','watch'],['tracker','Pregnancy journey','baby'],['postpartum','Postpartum care','heart'],['alerts','Health alerts','shield']] : role==='doctor' ? [['dashboard','Overview','home'],['doctor-appointments','Appointments','calendar'],['availability','Availability','calendar'],['patients','My patients','users'],['alerts','Patient alerts','shield']] : [['dashboard','Overview','home'],['admin-doctors','Doctor verification','shield'],['admin-users','Users','users'],['admin-appointments','Appointments','calendar']];
 return `<div class="layout"><aside class="sidebar"><a class="brand" href="#"><span class="brand-mark">M</span><span>MomSafe <b>AI</b><small>MATERNAL CARE</small></span></a><div class="profile-mini"><div class="avatar">${esc((state.user?.full_name||'U').slice(0,1).toUpperCase())}</div><div><strong>${esc(state.user?.full_name)}</strong><small>${esc(role)} portal</small></div></div><nav>${nav.map(([id,label,ic])=>`<button class="nav-link ${active===id?'active':''}" data-page="${id}"><span>${icon(ic)}</span>${label}</button>`).join('')}</nav><button class="nav-link logout" id="logout"><span>${icon('logout')}</span>Sign out</button><div class="sidebar-note">Care that connects<br/><b>every step of the journey.</b></div></aside><main class="main"><header class="topbar"><div><div class="eyebrow">MATERNAL HEALTH COMPANION</div><h1>${pageTitle(active)}</h1></div><div class="top-actions"><span class="status-pill"><i></i> Secure workspace</span><button class="icon-button" data-page="${role==='admin'?'admin-doctors':'alerts'}">♧</button><div class="avatar small">${esc((state.user?.full_name||'U').slice(0,1).toUpperCase())}</div></div></header><section class="content">${content}</section><footer>MomSafe AI · Health information is supportive and does not replace professional medical care.</footer></main></div><div id="toast" class="toast"></div>`;
}
function pageTitle(p){return ({dashboard:'Your care overview',reports:'Medical reports',assistant:'AI health assistant',doctors:'Find a doctor',appointments:'Your appointments',nutrition:'Food & Nutrition',exercise:'Exercise & wellness',wearables:'Smart health tracking',tracker:'Pregnancy journey',postpartum:'Postpartum care',alerts:'Health alerts','doctor-appointments':'Appointment requests',availability:'Manage availability',patients:'My patients','admin-doctors':'Doctor verification','admin-users':'User management','admin-appointments':'Appointment overview'})[p]||'MomSafe AI';}
function momsafeLogoSvg(size=36){
 return `<svg width="${size}" height="${size}" viewBox="0 0 48 48" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
  <defs>
   <linearGradient id="msHeartGrad" x1="6" y1="8" x2="42" y2="40" gradientUnits="userSpaceOnUse">
    <stop offset="0%" stop-color="#197b6d"/>
    <stop offset="55%" stop-color="#4d4ca8"/>
    <stop offset="100%" stop-color="#7c3aed"/>
   </linearGradient>
  </defs>
  <path d="M24 41.5C24 41.5 6.5 30.2 6.5 17.5C6.5 11.7 11.1 7.2 16.7 7.2C20 7.2 22.8 8.8 24 11.2C25.2 8.8 28 7.2 31.3 7.2C36.9 7.2 41.5 11.7 41.5 17.5C41.5 30.2 24 41.5 24 41.5Z" stroke="url(#msHeartGrad)" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round" fill="rgba(255,255,255,0.65)"/>
  <path d="M22.2 17.3C22.2 15.5 23.6 14 25.4 14C27.2 14 28.6 15.5 28.6 17.3C28.6 19 27.3 20.4 25.6 20.5C29.4 22.3 31.1 26.8 28.9 31C27.5 33.7 24.4 35.1 21.8 34.4C18.8 33.6 17.1 30.4 18.2 27.2C19 24.9 21 23.6 22.6 22.7C21.2 21.7 22.2 19.3 22.2 17.3Z" stroke="#7c3aed" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
  <circle cx="22.8" cy="28.3" r="2.1" fill="#7c3aed" opacity="0.85"/>
 </svg>`;
}

function renderAuth(){
 const savedEmail = localStorage.getItem('momsafe_remember_email') || '';
 const featureNodes = [
  { cls:'fn-1', label:'Health<br/>Monitoring', color:'#6d46c1', bg:'#f5f0ff', icon:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M19.5 12.6L12 20l-7.5-7.4a5 5 0 0 1 7.5-6.6 5 5 0 0 1 7.5 6.6z"/><path d="M7.5 12h2.2l1.3-2.5 2 5 1.3-2.5h2.2"/></svg>' },
  { cls:'fn-2', label:'Doctor<br/>Appointments', color:'#a855f7', bg:'#faf2ff', icon:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><rect x="3.5" y="5" width="17" height="15.5" rx="2.5"/><path d="M8 3v3.5M16 3v3.5M3.5 9.5h17"/><path d="M12 12.5v4M10 14.5h4"/></svg>' },
  { cls:'fn-3', label:'Nutrition<br/>&amp; Diet', color:'#ec4899', bg:'#fff1f6', icon:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M12 7c-2.5-2-6.5-.5-6.5 4.2 0 4.5 2.8 8.8 5.2 8.8.8 0 1-.4 1.3-.4s.5.4 1.3.4c2.4 0 5.2-4.3 5.2-8.8C18.5 6.5 14.5 5 12 7z"/><path d="M12 7c0-2 1.2-3.5 3-4"/></svg>' },
  { cls:'fn-4', label:'Exercise<br/>&amp; Yoga', color:'#7e22ce', bg:'#f6f0ff', icon:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="5.5" r="2"/><path d="M12 8.5v5"/><path d="M8 12.5c1.5-1.5 2.5-2 4-2s2.5.5 4 2"/><path d="M6.5 18.5c2-1.5 3.8-2 5.5-2s3.5.5 5.5 2"/><path d="M8 18.5l4-3 4 3"/></svg>' },
  { cls:'fn-5', label:'Wearable<br/>Integration', color:'#6366f1', bg:'#f1f3ff', icon:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><rect x="6.5" y="6" width="11" height="12" rx="3"/><path d="M9 6V3.5h6V6M9 18v2.5h6V18"/><path d="M12 14.2l-2-2a1.4 1.4 0 0 1 2-2 1.4 1.4 0 0 1 2 2l-2 2z"/></svg>' },
  { cls:'fn-6', label:'Pregnancy &amp;<br/>Postpartum Care', color:'#8b5cf6', bg:'#f5f1ff', icon:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="6.5" r="2.2"/><path d="M8.5 19.5v-5a3.5 3.5 0 0 1 7 0v5"/><circle cx="16.5" cy="14" r="1.4"/><path d="M12 14.5c1.8 0 3.2 1.2 3.2 3"/></svg>' },
 ];

 $('#app').innerHTML=`
 <div class="ms-landing">
  <div class="ms-bg-decor" aria-hidden="true">
   <svg class="ms-ribbon" viewBox="0 0 360 180" fill="none"><path d="M350 22C295 20 278 65 256 75C232 86 218 48 242 32C264 17 288 44 268 74C244 109 182 104 128 96" stroke="#c7a8f5" stroke-width="1.6" stroke-linecap="round" opacity="0.65"/><path d="M308 32c-4-7-14-7-17 1-3 8 8 17 17 24 9-7 20-16 17-24-3-8-13-8-17-1z" stroke="#b98cf2" stroke-width="1.5" fill="rgba(216,191,252,0.22)"/></svg>
   <svg class="ms-botanical" viewBox="0 0 360 320" fill="none">
    <path d="M10 315C45 245 78 190 120 132" stroke="#7aaea3" stroke-width="2" stroke-linecap="round" opacity="0.45"/>
    <path d="M55 318C85 262 115 225 162 182" stroke="#9b87c7" stroke-width="1.8" stroke-linecap="round" opacity="0.4"/>
    <ellipse cx="78" cy="202" rx="14" ry="7" transform="rotate(-35 78 202)" fill="#9ac5bb" opacity="0.45"/>
    <ellipse cx="105" cy="166" rx="13" ry="6.5" transform="rotate(25 105 166)" fill="#8ab8ad" opacity="0.45"/>
    <ellipse cx="52" cy="242" rx="15" ry="7" transform="rotate(-48 52 242)" fill="#8ab8ad" opacity="0.4"/>
    <ellipse cx="132" cy="212" rx="12" ry="6" transform="rotate(-20 132 212)" fill="#b9a5df" opacity="0.45"/>
    <circle cx="122" cy="130" r="8" fill="#e6b8dc" opacity="0.65"/>
    <circle cx="164" cy="180" r="7" fill="#d5b8f2" opacity="0.65"/>
    <circle cx="70" cy="158" r="6" fill="#f0c7de" opacity="0.65"/>
   </svg>
   <div class="ms-wave-bottom"></div>
  </div>

  <header class="ms-topnav">
   <a href="#home" class="ms-brand" id="nav-home">
    ${momsafeLogoSvg(38)}
    <span>MomSafe AI</span>
   </a>
   <nav class="ms-navlinks" aria-label="Primary">
    <a href="#home" class="active" data-nav="home">Home</a>
    <a href="#features" data-nav="features">Features</a>
    <a href="#about" data-nav="about">About</a>
   </nav>
   <div class="ms-nav-spacer" aria-hidden="true"></div>
  </header>

  <main class="ms-hero-grid">
   <section class="ms-hero-left">
    <div class="ms-hero-copy">
     <h1 class="ms-hero-title">
      <span class="ms-teal">Complete</span> <em class="ms-italic">Care for</em><br/>
      <span class="ms-purple">Every Mother</span>
     </h1>
     <p class="ms-hero-sub">AI-powered maternal healthcare platform for a safer, healthier pregnancy and beyond.</p>
     <div class="ms-trust-pills">
      <span class="ms-pill">
       <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.7"><circle cx="10" cy="10" r="7.5"/><path d="M7 10.2l2 2 4-4.2" stroke-linecap="round" stroke-linejoin="round"/></svg>
       AI Guidance
      </span>
      <span class="ms-pill">
       <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.7"><circle cx="10" cy="6.5" r="3"/><path d="M4.5 16.5a5.5 5.5 0 0 1 11 0" stroke-linecap="round"/></svg>
       Expert Doctors
      </span>
      <span class="ms-pill">
       <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M10 3l6 2.5v4.5c0 3.7-2.5 6.3-6 7.5-3.5-1.2-6-3.8-6-7.5V5.5L10 3z"/><path d="M10 12.2l-2-1.8a1.3 1.3 0 0 1 2-1.6 1.3 1.3 0 0 1 2 1.6l-2 1.8z"/></svg>
       Personalized Care
      </span>
     </div>
    </div>

    <div class="ms-visual-stage">
     <div class="ms-mother-halo" aria-hidden="true"></div>
     <img src="/hero-mother.png" alt="Serene pregnant mother cradling her baby bump" class="ms-mother-img"/>
     <svg class="ms-arc-guide" viewBox="0 0 420 420" fill="none" aria-hidden="true">
      <path d="M88 30C215 35 305 128 305 235C305 322 252 385 182 406" stroke="url(#arcGrad)" stroke-width="2" stroke-dasharray="4 6" opacity="0.45"/>
      <defs><linearGradient id="arcGrad" x1="88" y1="30" x2="210" y2="406" gradientUnits="userSpaceOnUse"><stop stop-color="#a78bfa"/><stop offset="1" stop-color="#c4b5fd"/></linearGradient></defs>
     </svg>
     <div class="ms-feature-orbit">
      ${featureNodes.map(n=>`
       <button type="button" class="ms-orbit-node ${n.cls}" data-feature="${n.label.replace(/<br\/>/g,' ').replace('&amp;','&')}">
        <span class="ms-orbit-icon" style="color:${n.color};background:${n.bg}">${n.icon}</span>
        <span class="ms-orbit-label">${n.label}</span>
       </button>
      `).join('')}
     </div>
    </div>
   </section>

   <section class="ms-auth-col">
    <div class="ms-auth-card">
     <div class="ms-card-brand">
      ${momsafeLogoSvg(38)}
      <span>MomSafe AI</span>
     </div>

     <form id="login-form" class="ms-form">
      <div class="ms-card-head">
       <h2>Sign In</h2>
       <p>Access your personalized maternal care space.</p>
      </div>

      <div class="ms-role-tabs" role="tablist" aria-label="Account role">
       <button type="button" class="ms-role-tab active" data-role="patient">
        <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="10" cy="6.5" r="3"/><path d="M4.5 16.5a5.5 5.5 0 0 1 11 0" stroke-linecap="round"/></svg>
        Patient
       </button>
       <button type="button" class="ms-role-tab" data-role="doctor">
        <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M5.5 4.5v4a3.5 3.5 0 0 0 7 0v-4" stroke-linecap="round"/><path d="M9 12v1.8a3.2 3.2 0 0 0 6.4 0V11"/><circle cx="15.4" cy="9.8" r="1.4"/></svg>
        Doctor
       </button>
       <button type="button" class="ms-role-tab" data-role="admin">
        <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M10 2.8l5.8 2.3v4.4c0 3.8-2.4 6.5-5.8 7.7-3.4-1.2-5.8-3.9-5.8-7.7V5.1L10 2.8z"/><path d="M7.6 10.1l1.7 1.7 3.3-3.4" stroke-linecap="round" stroke-linejoin="round"/></svg>
        Admin
       </button>
      </div>

      <div class="ms-input-group">
       <span class="ms-input-icon" aria-hidden="true">
        <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.7"><rect x="2.8" y="4.5" width="14.4" height="11" rx="2"/><path d="M3.5 5.5L10 10.6l6.5-5.1" stroke-linecap="round" stroke-linejoin="round"/></svg>
       </span>
       <input name="email" type="email" placeholder="Email address" value="${esc(savedEmail)}" required autocomplete="email"/>
      </div>

      <div class="ms-input-group">
       <span class="ms-input-icon" aria-hidden="true">
        <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.7"><rect x="4.2" y="8.8" width="11.6" height="8" rx="2"/><path d="M7 8.8V6.5a3 3 0 0 1 6 0v2.3" stroke-linecap="round"/></svg>
       </span>
       <input name="password" id="login-password" type="password" placeholder="Password" required autocomplete="current-password"/>
       <button type="button" class="ms-eye-btn" id="toggle-pw" aria-label="Toggle password visibility">
        <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M2.5 10s2.8-5 7.5-5 7.5 5 7.5 5-2.8 5-7.5 5-7.5-5-7.5-5z"/><circle cx="10" cy="10" r="2.2"/><path d="M3.5 3.5l13 13" stroke-linecap="round"/></svg>
       </button>
      </div>

      <div class="ms-form-row">
       <label class="ms-remember"><input type="checkbox" id="remember-me" ${savedEmail?'checked':''}/> Remember me</label>
       <button type="button" class="ms-link" id="forgot-password-btn">Forgot password?</button>
      </div>

      <button class="ms-submit-btn" type="submit">Sign In <span>→</span></button>

      <div class="ms-switch-row">
       New to MomSafe AI? <button type="button" class="ms-link bold" id="show-register">Create an account</button>
       <span class="ms-demo-sep">·</span>
       <button type="button" class="ms-link" id="fill-demo-btn">Use demo Patient</button>
      </div>

      <div class="ms-divider"><span>or continue with</span></div>

      <div class="ms-social-row">
       <button type="button" class="ms-social-btn" data-sso="Google">
        <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><path fill="#EA4335" d="M12 10.2v3.9h5.5c-.2 1.3-1.5 3.8-5.5 3.8-3.3 0-6-2.7-6-6s2.7-6 6-6c1.9 0 3.1.8 3.9 1.5l2.6-2.5C16.8 3.4 14.6 2.5 12 2.5 6.8 2.5 2.5 6.8 2.5 12s4.3 9.5 9.5 9.5c5.5 0 9.1-3.8 9.1-9.2 0-.6-.1-1.1-.2-1.6H12z"/><path fill="#4285F4" d="M21.1 12.3c0-.6-.1-1.1-.2-1.6H12v3.9h5.5c-.3 1.2-1 2.2-2.1 2.9l3.3 2.5c1.9-1.8 2.4-4.5 2.4-7.7z"/><path fill="#FBBC05" d="M6 14.3c-.2-.7-.4-1.5-.4-2.3s.1-1.6.4-2.3L2.7 7.1C1.9 8.6 1.5 10.2 1.5 12s.4 3.4 1.2 4.9L6 14.3z"/><path fill="#34A853" d="M12 21.5c2.6 0 4.8-.9 6.4-2.3l-3.3-2.5c-.9.6-2 .9-3.1.9-2.4 0-4.4-1.6-5.1-3.8l-3.3 2.6c1.6 3.1 4.8 5.1 8.4 5.1z"/></svg>
        Google
       </button>
       <button type="button" class="ms-social-btn" data-sso="Microsoft">
        <svg width="17" height="17" viewBox="0 0 21 21" aria-hidden="true"><rect x="1" y="1" width="9" height="9" fill="#F25022"/><rect x="11" y="1" width="9" height="9" fill="#7FBA00"/><rect x="1" y="11" width="9" height="9" fill="#00A4EF"/><rect x="11" y="11" width="9" height="9" fill="#FFB900"/></svg>
        Microsoft
       </button>
      </div>
     </form>

     <form id="register-form" class="ms-form hidden">
      <div class="ms-card-head">
       <h2>Create Account</h2>
       <p>Start your personalized maternal care journey.</p>
      </div>

      <div class="ms-role-tabs ms-role-tabs-two" role="tablist" aria-label="Registration role">
       <button type="button" class="ms-role-tab active" data-reg-role="patient">Patient</button>
       <button type="button" class="ms-role-tab" data-reg-role="doctor">Doctor</button>
      </div>
      <input type="hidden" name="role" id="reg-role-input" value="patient"/>

      <div class="ms-input-group compact-in">
       <input name="full_name" required minlength="2" placeholder="Full name"/>
      </div>
      <div class="ms-input-group compact-in">
       <input name="email" type="email" required placeholder="Email address"/>
      </div>
      <div class="ms-reg-split">
       <div class="ms-input-group compact-in"><input name="phone" placeholder="Phone (optional)"/></div>
       <div class="ms-input-group compact-in"><input name="password" type="password" required minlength="8" placeholder="Password (8+ chars)"/></div>
      </div>

      <div id="doctor-fields" class="ms-doc-fields hidden">
       <div class="ms-reg-split">
        <div class="ms-input-group compact-in"><input name="specialization" placeholder="Specialization (e.g. OB/GYN)"/></div>
        <div class="ms-input-group compact-in"><input name="qualifications" placeholder="Qualifications (MBBS, MD)"/></div>
       </div>
       <div class="ms-reg-split">
        <div class="ms-input-group compact-in"><input name="license_number" placeholder="License number"/></div>
        <div class="ms-input-group compact-in"><input name="experience_years" type="number" min="0" placeholder="Years exp."/></div>
       </div>
       <div class="ms-reg-split">
        <div class="ms-input-group compact-in"><input name="hospital" placeholder="Hospital / clinic"/></div>
        <div class="ms-input-group compact-in"><input name="city" placeholder="City"/></div>
       </div>
      </div>

      <label id="lmp-field" class="ms-date-field">
       <span>Last menstrual period (optional)</span>
       <input name="last_menstrual_period" type="date"/>
      </label>

      <button class="ms-submit-btn" type="submit">Create Account <span>→</span></button>

      <div class="ms-switch-row">
       Already have an account? <button type="button" class="ms-link bold" id="show-login">Sign In</button>
      </div>
     </form>
    </div>
   </section>
  </main>

  <div id="ms-info-modal" class="ms-modal hidden" role="dialog" aria-modal="true">
   <div class="ms-modal-box">
    <button type="button" class="ms-modal-close" id="ms-modal-close" aria-label="Close">×</button>
    <div id="ms-modal-body"></div>
   </div>
  </div>
 </div>
 <div id="toast" class="toast"></div>`;

 const isLocalDemo = import.meta.env.DEV || ['localhost', '127.0.0.1'].includes(window.location.hostname);
 let selectedLoginRole = 'patient';
 const syncDemoBtn = () => {
  const b = $('#fill-demo-btn');
  if (!b) return;
  b.textContent = selectedLoginRole === 'doctor' ? 'Use demo Doctor' : selectedLoginRole === 'admin' ? (isLocalDemo ? 'Use demo Admin' : 'Demo accounts') : 'Use demo Patient';
 };
 document.querySelectorAll('[data-role]').forEach(btn => {
  btn.onclick = () => {
   selectedLoginRole = btn.dataset.role;
   document.querySelectorAll('[data-role]').forEach(b => b.classList.toggle('active', b === btn));
   syncDemoBtn();
  };
 });

 const setRegRole = (role) => {
  const r = role === 'doctor' ? 'doctor' : 'patient';
  $('#reg-role-input').value = r;
  document.querySelectorAll('[data-reg-role]').forEach(b => b.classList.toggle('active', b.dataset.regRole === r));
  $('#doctor-fields').classList.toggle('hidden', r !== 'doctor');
  $('#lmp-field').classList.toggle('hidden', r === 'doctor');
 };
 document.querySelectorAll('[data-reg-role]').forEach(btn => btn.onclick = () => setRegRole(btn.dataset.regRole));

 $('#show-register').onclick = () => {
  $('#login-form').classList.add('hidden');
  $('#register-form').classList.remove('hidden');
  setRegRole(selectedLoginRole === 'doctor' ? 'doctor' : 'patient');
 };
 $('#show-login').onclick = () => {
  $('#register-form').classList.add('hidden');
  $('#login-form').classList.remove('hidden');
 };

 $('#toggle-pw').onclick = () => {
  const pw = $('#login-password');
  pw.type = pw.type === 'password' ? 'text' : 'password';
 };

 const openInfoModal = (html) => {
  $('#ms-modal-body').innerHTML = html;
  $('#ms-info-modal').classList.remove('hidden');
 };
 $('#ms-modal-close').onclick = () => $('#ms-info-modal').classList.add('hidden');
 $('#ms-info-modal').onclick = (e) => { if (e.target.id === 'ms-info-modal') $('#ms-info-modal').classList.add('hidden'); };

 document.querySelectorAll('[data-nav]').forEach(link => {
  link.onclick = (e) => {
   e.preventDefault();
   const nav = link.dataset.nav;
   document.querySelectorAll('[data-nav]').forEach(a => a.classList.toggle('active', a === link));
   if (nav === 'features') {
    openInfoModal(`<h3>MomSafe AI Features</h3><p>Everything needed to support mothers, doctors, and care teams in one place:</p><ul><li><b>Health Monitoring:</b> Vital tracking, symptom danger checks, and smart alerts.</li><li><b>Doctor Appointments:</b> Browse verified clinicians, book online or in-person slots, and share records with explicit consent.</li><li><b>Nutrition &amp; Diet:</b> Trimester-aware meal plans, hydration tracking, and food logging.</li><li><b>Exercise &amp; Yoga:</b> Safe, doctor-aware gentle movement routines.</li><li><b>Wearable Integration:</b> Sync health metrics or preview trends with labelled demo data.</li><li><b>Pregnancy &amp; Postpartum Care:</b> Week-by-week milestones, reminders, and recovery check-ins.</li></ul>`);
   } else if (nav === 'about') {
    openInfoModal(`<h3>About MomSafe AI</h3><p>MomSafe AI is a maternal healthcare support platform designed to bridge pregnancy and postpartum care for mothers and clinicians.</p><p><b>Clinical Safety Note:</b> MomSafe AI is a decision-support companion and does not replace professional medical advice or emergency care. Always consult a qualified healthcare provider for urgent symptoms.</p>`);
   }
  };
 });

 document.querySelectorAll('.ms-orbit-node').forEach(node => {
  node.onclick = () => notify(`${node.dataset.feature} — Sign in to explore this module`);
 });

 $('#forgot-password-btn').onclick = () => {
  openInfoModal(`<h3>Resetting Your Password &amp; Demo Accounts</h3>
   <p>Self-service password reset emails are not enabled in this local environment. Please contact your clinic or platform administrator to reset your account credentials.</p>
   <p><b>Demo Customer (Patient) accounts</b> (password: <code>Demo@12345</code>):</p>
   <ul>
    <li><code>demo.patient@momsafe.demo</code> — Demo Patient (18 wks, Hyderabad)</li>
    <li><code>customer1@momsafe.demo</code> — Priya Nair (24 wks, Hyderabad)</li>
    <li><code>customer2@momsafe.demo</code> — Meera Patel (34 wks, Bengaluru)</li>
    <li><code>customer3@momsafe.demo</code> — Lakshmi Devi (Postpartum, Visakhapatnam)</li>
   </ul>
   <p style="margin-top:10px;"><b>Demo Doctor accounts</b> (password: <code>Demo@12345</code>):</p>
   <ul>
    <li><code>demo.doctor@momsafe.demo</code> — Dr. Demo Sharma (Approved, Hyderabad)</li>
    <li><code>doctor1@momsafe.demo</code> — Dr. Kavitha Rao (Approved, Bengaluru)</li>
    <li><code>doctor2@momsafe.demo</code> — Dr. Arjun Verma (Approved, Hyderabad)</li>
    <li><code>doctor3@momsafe.demo</code> — Dr. Sneha Iyer (Approved, Visakhapatnam)</li>
    <li><code>demo.doctor2@momsafe.demo</code> — Dr. Demo Reddy (Pending verification)</li>
   </ul>
   ${isLocalDemo ? `<p style="margin-top:10px;"><b>Local Admin account:</b> <code>admin@momsafe.demo</code> / <code>Admin@12345</code></p>` : ''}`);
 };

 $('#fill-demo-btn').onclick = () => {
  const emailInput = $('#login-form input[name="email"]');
  const pwInput = $('#login-password');
  if (selectedLoginRole === 'admin') {
   if (!isLocalDemo) {
    $('#forgot-password-btn').click();
    return;
   }
   emailInput.value = 'admin@momsafe.demo';
   pwInput.value = 'Admin@12345';
   notify('Filled local admin demo credentials — click Sign In →');
   return;
  }
  emailInput.value = selectedLoginRole === 'doctor' ? 'demo.doctor@momsafe.demo' : 'customer1@momsafe.demo';
  pwInput.value = 'Demo@12345';
  notify(`Filled ${selectedLoginRole} demo credentials — click Sign In →`);
 };

 let googleClientId = window.MOMSAFE_GOOGLE_CLIENT_ID || import.meta.env?.VITE_GOOGLE_CLIENT_ID || '';
 const loadGoogleGsi = () => new Promise((resolve, reject) => {
  if (window.google?.accounts?.oauth2) return resolve(window.google);
  const existing = document.querySelector('script[data-gsi="1"]');
  if (existing) {
   existing.addEventListener('load', () => resolve(window.google), { once: true });
   existing.addEventListener('error', () => reject(new Error('Failed to load Google Sign-In script')), { once: true });
   return;
  }
  const s = document.createElement('script');
  s.src = 'https://accounts.google.com/gsi/client';
  s.async = true;
  s.defer = true;
  s.dataset.gsi = '1';
  s.onload = () => window.google?.accounts?.oauth2 ? resolve(window.google) : reject(new Error('Google Identity Services unavailable'));
  s.onerror = () => reject(new Error('Could not load Google Sign-In. Check your internet connection.'));
  document.head.appendChild(s);
 });

 // Preload provider config quietly
 api('/api/auth/providers').then(p => { if (p?.google?.client_id) googleClientId = p.google.client_id; }).catch(() => {});

 document.querySelectorAll('[data-sso]').forEach(btn => {
  btn.onclick = async () => {
   const provider = btn.dataset.sso;
   if (provider !== 'Google') {
    notify(`${provider} sign-in requires OAuth configuration; please sign in with email & password.`, 'error');
    return;
   }
   btn.disabled = true;
   try {
    if (!googleClientId) {
     const p = await api('/api/auth/providers').catch(() => null);
     googleClientId = p?.google?.client_id || '';
    }
    if (!googleClientId) {
     btn.disabled = false;
     openInfoModal(`<h3>Configure Google Sign-In</h3>
      <p>To enable real <b>Continue with Google</b> authentication:</p>
      <ol style="padding-left:18px;display:grid;gap:8px;font-size:13.5px;color:#4f4769;">
       <li>Open <b>Google Cloud Console → APIs &amp; Services → Credentials</b> and create an <b>OAuth 2.0 Web Client ID</b>.</li>
       <li>Add <code>${esc(window.location.origin)}</code> under <b>Authorized JavaScript origins</b>.</li>
       <li>Set <code>GOOGLE_CLIENT_ID=your-client-id.apps.googleusercontent.com</code> in <code>MomSafe-AI/backend/.env</code> (the backend reloads automatically).</li>
      </ol>
      <p class="muted" style="margin-top:12px;">Once saved, click <b>Google</b> again to sign in with your Google account.</p>`);
     return;
    }
    const g = await loadGoogleGsi();
    const tokenClient = g.accounts.oauth2.initTokenClient({
     client_id: googleClientId,
     scope: 'openid email profile',
     callback: async (resp) => {
      if (resp?.error || !resp?.access_token) {
       notify(resp?.error_description || 'Google Sign-In was cancelled or failed.', 'error');
       btn.disabled = false;
       return;
      }
      try {
       const session = await api('/api/auth/google', {
        method: 'POST',
        body: { access_token: resp.access_token, role: selectedLoginRole },
       });
       setSession(session);
       await render();
      } catch (err) {
       notify(err.message, 'error');
      } finally {
       btn.disabled = false;
      }
     },
     error_callback: () => {
      notify('Google Sign-In popup closed or blocked by browser.', 'error');
      btn.disabled = false;
     },
    });
    tokenClient.requestAccessToken({ prompt: 'select_account' });
   } catch (err) {
    notify(err.message, 'error');
    btn.disabled = false;
   }
  };
 });

 $('#login-form').onsubmit = async e => {
  e.preventDefault();
  const f = new FormData(e.target);
  const email = String(f.get('email') || '').trim();
  if ($('#remember-me').checked) localStorage.setItem('momsafe_remember_email', email);
  else localStorage.removeItem('momsafe_remember_email');
  try {
   setSession(await api('/api/auth/login', { method:'POST', body:{ email, password: f.get('password') } }));
   await render();
  } catch (err) { notify(err.message, 'error'); }
 };

 $('#register-form').onsubmit = async e => {
  e.preventDefault();
  const f = new FormData(e.target), role = f.get('role');
  const body = { email: f.get('email'), password: f.get('password'), full_name: f.get('full_name'), phone: f.get('phone') || null };
  if (role === 'patient') {
   body.last_menstrual_period = f.get('last_menstrual_period') || null;
  } else {
   for (const k of ['specialization', 'qualifications', 'license_number', 'hospital', 'city']) body[k] = f.get(k) || null;
   body.experience_years = Number(f.get('experience_years') || 0);
  }
  try {
   setSession(await api(`/api/auth/register/${role}`, { method:'POST', body }));
   await render();
  } catch (err) { notify(err.message, 'error'); }
 };
}
const card=(title,body,extra='')=>`<article class="card ${extra}"><div class="card-title">${title}</div>${body}</article>`;
const stat=(label,value,sub,ic='✦')=>`<div class="stat-card"><div class="stat-icon">${ic}</div><div class="stat-label">${label}</div><div class="stat-value">${value??'—'}</div><div class="stat-sub">${sub||''}</div></div>`;
function field(label,name,type='text',placeholder='',extra=''){return `<label>${label}<input name="${name}" type="${type}" placeholder="${placeholder}" ${extra}/></label>`}
function empty(msg){return `<div class="empty"><span>✧</span><b>${msg}</b><small>Information will appear here when available.</small></div>`}
async function loadPage(){
 const p=state.page;
 const role=state.user?.role||'patient';
 const allowed = role==='admin'
  ? new Set(['dashboard','admin-doctors','admin-users','admin-appointments'])
  : role==='doctor'
   ? new Set(['dashboard','doctor-appointments','availability','patients','alerts'])
   : new Set(['dashboard','reports','assistant','doctors','appointments','nutrition','exercise','wearables','tracker','postpartum','alerts']);
 if(!allowed.has(p)) { state.page='dashboard'; return dashboardPage(); }
 if(p==='dashboard') return dashboardPage();
 if(p==='reports') return reportsPage(); if(p==='assistant') return assistantPage(); if(p==='doctors') return doctorsPage(); if(p==='appointments'||p==='doctor-appointments') return appointmentsPage();
 if(p==='nutrition') return nutritionPage(); if(p==='exercise') return exercisePage(); if(p==='wearables') return wearablesPage(); if(p==='tracker') return trackerPage(); if(p==='postpartum') return postpartumPage(); if(p==='alerts') return alertsPage();
 if(p==='availability') return availabilityPage(); if(p==='patients') return patientsPage(); if(p==='admin-doctors') return adminDoctorsPage(); if(p==='admin-users') return adminUsersPage(); if(p==='admin-appointments') return adminAppointmentsPage();
 return dashboardPage();
}
async function dashboardPage(){const role=state.user.role;if(role==='doctor'){const d=await api('/api/doctor/dashboard');return `<div class="welcome"><div><span class="eyebrow">DOCTOR WORKSPACE</span><h2>Welcome, Dr. ${esc(state.user.full_name)}</h2><p>Review requests and support your patients.</p></div><span class="badge ${d.verification_status==='approved'?'green':'amber'}">${esc(d.verification_status)}</span></div><div class="stats">${stat('Pending requests',d.pending_requests,'Awaiting your response','◷')}${stat('Upcoming visits',d.upcoming,'Accepted appointments','▦')}${stat('Completed consultations',d.total_consultations,'Total completed','✓')}${stat('Shared patients',d.patients_with_access,'Consent granted','♡')}</div>${card('Quick actions',`<div class="quick-grid"><button data-page="doctor-appointments">Review appointments →</button><button data-page="availability">Set availability →</button><button data-page="patients">View patients →</button><button data-page="alerts">Review health alerts →</button></div>`)}`}
 if(role==='admin'){const d=await api('/api/admin/dashboard');return `<div class="welcome"><div><span class="eyebrow">ADMINISTRATION</span><h2>Platform overview</h2><p>Monitor MomSafe operations and verification.</p></div></div><div class="stats">${stat('Patients',d.patients,'Registered patients','♡')}${stat('Doctors',d.doctors,`${d.approved_doctors} approved`,'✚')}${stat('Appointments',d.appointments,'All statuses','▦')}${stat('Open alerts',d.open_alerts,'Needs attention','!')}</div>${card('Administration',`<div class="quick-grid"><button data-page="admin-doctors">Verify doctors →</button><button data-page="admin-users">Manage users →</button><button data-page="admin-appointments">View appointments →</button></div>`)}`}
 const [d,pr,alerts]=await Promise.all([api('/api/patient/dashboard'),api('/api/patient/pregnancy'),api('/api/ai/alerts').catch(()=>[])]);
 return `<div class="welcome"><div><span class="eyebrow">YOUR MATERNAL CARE SPACE</span><h2>Hello, ${esc(state.user.full_name.split(' ')[0])} <span class="wave">✦</span></h2><p>Small steps, supported care. Here's your health overview.</p></div><span class="badge green">Private & secure</span></div><div class="hero-strip"><div><span class="eyebrow">YOUR PREGNANCY JOURNEY</span><h3>${pr.stage==='pregnant'?`Week ${pr.week||'—'} · Trimester ${pr.trimester||'—'}`:pr.stage==='postpartum'?'Postpartum recovery':'Your health journey'}</h3><p>${esc(pr.milestone||'Your care information is ready when you are.')}</p></div><div class="progress-ring"><b>${pr.progress_pct??0}%</b><small>journey</small></div></div><div class="stats">${stat('Pregnancy week',pr.week??'—',pr.trimester?`Trimester ${pr.trimester}`:'Add your LMP in profile','♡')}${stat('Days to due date',pr.days_to_due??'—','Estimated from your dates','◷')}${stat('Upcoming appointments',(d.upcoming_appointments||[]).length,'Your scheduled care','▦')}${stat('Health alerts',d.open_alerts??alerts.length,(d.open_alerts||alerts.length)?'Please review alerts':'No open alerts','✚')}</div><div class="grid-two">${card('Your care shortcuts',`<div class="quick-grid"><button data-page="reports">Upload a report →</button><button data-page="doctors">Find a doctor →</button><button data-page="nutrition">View meal ideas →</button><button data-page="wearables">Connect a wearable →</button></div>`)}${card('A gentle reminder',`<div class="reminder-box"><span>♡</span><div><b>Your care is personal.</b><p>Use your dashboard to keep reports, appointments and wellness information together. Contact your clinician whenever you have concerns.</p></div></div>`)}</div>`;
}
async function downloadReportFile(path, filename){
 const res = await fetch(`${API}${path}`, { headers: state.token ? { Authorization: `Bearer ${state.token}` } : {} });
 if (!res.ok) throw new Error('Could not download report file');
 const blob = await res.blob();
 const url = URL.createObjectURL(blob);
 const a = document.createElement('a');
 a.href = url;
 a.download = filename;
 document.body.appendChild(a);
 a.click();
 a.remove();
 setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function openReportModal(r){
 document.getElementById('report-modal')?.remove();
 const modal = document.createElement('div');
 modal.id = 'report-modal';
 modal.className = 'ms-modal';
 modal.setAttribute('role', 'dialog');
 modal.setAttribute('aria-modal', 'true');
 const summary = r.summary || r.ai_summary || 'No summary available.';
 const vals = Array.isArray(r.values) ? r.values : [];
 const terms = Array.isArray(r.terminology) ? r.terminology : [];
 modal.innerHTML = `<div class="ms-modal-box report-modal-box">
  <button type="button" class="ms-modal-close" id="rep-close" aria-label="Close">×</button>
  <div class="rep-modal-head">
   <div>
    <span class="eyebrow">MEDICAL REPORT ANALYSIS</span>
    <h3>${esc(r.title)}</h3>
    <small class="muted">${fmtDay(r.report_date || r.created_at)} · ${esc((r.file_type||'document').toUpperCase())} · ${r.shared_with_doctors ? 'Shared with consented doctors' : 'Private'}</small>
   </div>
   <span class="badge ${r.shared_with_doctors?'green':'neutral'}">${r.shared_with_doctors?'Shared':'Private'}</span>
  </div>

  <div class="rep-section">
   <div class="rep-sec-title">Plain-language AI summary</div>
   <div class="rep-summary-box">${esc(summary)}</div>
  </div>

  ${r.comparison_note ? `<div class="alert info"><b>Comparison with prior report:</b> ${esc(r.comparison_note)}</div>` : ''}

  ${vals.length ? `<div class="rep-section">
   <div class="rep-sec-title">Extracted test values (${vals.length})</div>
   <div class="table-wrap"><table><thead><tr><th>Test</th><th>Value</th><th>Reference</th><th>Flag</th></tr></thead><tbody>
    ${vals.map(v=>`<tr><td><b>${esc(v.test_name)}</b></td><td>${esc(v.value)} ${esc(v.unit||'')}</td><td>${esc(v.reference_range||'—')}</td><td>${v.flagged?'<span class="badge amber">Discuss</span>':'<span class="badge green">Normal</span>'}</td></tr>`).join('')}
   </tbody></table></div>
  </div>` : ''}

  ${terms.length ? `<div class="rep-section">
   <div class="rep-sec-title">Medical terms explained</div>
   <div class="rep-terms">${terms.map(t=>`<div class="rep-term"><b>${esc(t.term)}:</b> <span>${esc(t.explanation)}</span></div>`).join('')}</div>
  </div>` : ''}

  <div class="booking-actions rep-modal-actions">
   <button type="button" class="btn secondary" id="rep-dl-summary">Download summary (.txt)</button>
   ${r.has_file ? `<button type="button" class="btn secondary" id="rep-dl-file">Download original</button>` : ''}
   <button type="button" class="btn primary" id="rep-done">Close</button>
  </div>
 </div>`;
 document.body.appendChild(modal);
 const close = () => modal.remove();
 $('#rep-close', modal).onclick = close;
 $('#rep-done', modal).onclick = close;
 modal.onclick = (e) => { if (e.target === modal) close(); };
 $('#rep-dl-summary', modal).onclick = () => downloadReportFile(`/api/ai/reports/${r.id}/download`, `momsafe-report-${r.id}.txt`).catch(err => notify(err.message, 'error'));
 $('#rep-dl-file', modal)?.addEventListener('click', () => downloadReportFile(`/api/ai/reports/${r.id}/file`, `${r.title||'report'}.${r.file_type||'pdf'}`).catch(err => notify(err.message, 'error')));
}

async function reportsPage(){
 const rows = await api('/api/ai/reports');
 state.reports = rows;
 return `<div class="page-intro"><p>Keep your medical documents and AI-generated explanations in one secure place.</p></div>
 <div class="grid-two">
  <form id="report-upload" class="card form-card">
   <div class="card-title">Upload a medical report</div>
   ${field('Report title','title','text','e.g. Blood test report','required')}
   ${field('Report date','report_date','date')}
   <label>Language for summary<select name="language"><option value="en">English</option><option value="te">Telugu</option><option value="hi">Hindi</option></select></label>
   <label class="file-drop">Choose PDF, JPG or PNG<input name="file" type="file" accept=".pdf,.jpg,.jpeg,.png" required/></label>
   <label class="check"><input type="checkbox" name="ai_consent" required/> I consent to sending report content to the AI service for analysis.</label>
   <label class="check"><input type="checkbox" name="shared_with_doctors"/> Allow doctors I explicitly share records with to view this report.</label>
   <button class="btn primary" type="submit" id="report-submit-btn">Upload &amp; analyze →</button>
   <div class="rep-demo-row">
    <a class="btn secondary" href="/sample-prenatal-report.pdf" download="sample-prenatal-report.pdf">⬇ Download sample PDF</a>
    <button class="btn secondary" type="button" id="load-demo-report">✦ Load sample report</button>
   </div>
   <small class="muted">Need a test file? Download the sample prenatal PDF above, then upload it here (max 10 MB).</small>
  </form>
  ${card('Your reports', rows.length ? `<div class="list" id="reports-list">${rows.map(r => {
   const txt = r.summary || r.ai_summary || '';
   const valCount = (r.values || []).length;
   return `<div class="list-row rep-row" data-report-id="${r.id}">
    <div class="rep-row-main">
     <div class="rep-row-top">
      <b>${esc(r.title)}</b>
      <span class="badge ${r.shared_with_doctors?'green':'neutral'}">${r.shared_with_doctors?'Shared':'Private'}</span>
     </div>
     <small>${fmtDay(r.report_date || r.created_at)} · ${esc(r.file_type||'document')}${valCount?` · ${valCount} extracted values`:''}</small>
     <p>${esc(txt.slice(0, 175))}${txt.length > 175 ? '…' : ''}</p>
     <div class="rep-row-actions">
      <button type="button" class="btn tiny view-report" data-id="${r.id}">View analysis</button>
      <button type="button" class="btn tiny share-report" data-id="${r.id}" data-shared="${!r.shared_with_doctors}">${r.shared_with_doctors?'Make private':'Share with doctors'}</button>
      <button type="button" class="btn tiny danger delete-report" data-id="${r.id}">Delete</button>
     </div>
    </div>
   </div>`;
  }).join('')}</div>` : empty('No reports uploaded yet — upload a PDF/image or load the demo sample'))}
 </div>`;
}
async function assistantPage(){return `<div class="chat-layout"><div class="chat-info"><span class="eyebrow">MOMSAFE AI</span><h2>Ask with confidence.</h2><p>Ask general pregnancy and postpartum questions. Answers are grounded in trusted references where available.</p><div class="suggestions"><button class="suggestion">Explain common pregnancy checkups</button><button class="suggestion">What should I ask at my next visit?</button><button class="suggestion">Explain a medical term simply</button></div><small>Not for emergencies. If you have severe symptoms, seek urgent medical care.</small></div><div class="chat-card"><div id="chat-messages" class="chat-messages">${state.chat.length?state.chat.map(m=>`<div class="bubble ${m.role}">${esc(m.text)}</div>`).join(''):'<div class="chat-welcome"><span>✧</span><b>Hello, I’m your MomSafe assistant.</b><p>What would you like to understand today?</p></div>'}</div><form id="chat-form" class="chat-input"><select name="language"><option value="en">EN</option><option value="te">తెలుగు</option><option value="hi">हिन्दी</option></select><input name="question" placeholder="Type your question…" required/><button class="btn primary">Send ↑</button></form></div></div>`}
async function doctorsPage(){const docs=await api('/api/doctors');return `<div class="page-intro"><p>Find a verified doctor and request a consultation that works for you.</p></div><form id="doctor-search" class="filter-bar"><input name="q" placeholder="Doctor, specialization or hospital"/><input name="city" placeholder="City"/><select name="mode"><option value="">Any consultation</option><option value="online">Online</option><option value="offline">In person</option></select><button class="btn primary">Search</button></form><div id="doctor-results" class="doctor-grid">${doctorCards(docs)}</div>`}
function docName(name=''){
 const n = String(name || '').trim();
 return /^dr\.?\s/i.test(n) ? n : `Dr. ${n}`;
}

function doctorCards(docs){
 return docs.length ? docs.map(d=>`
  <article class="doctor-card">
   <div class="doctor-avatar">✚</div>
   <div class="doctor-main">
    <span class="badge green">Verified</span>
    <h3>${esc(docName(d.full_name))}</h3>
    <p>${esc(d.specialization)} · ${esc(d.qualifications)}</p>
    <small>${esc(d.hospital||'Independent practice')} · ${esc(d.city||'Location not listed')}</small>
    <div class="doctor-meta"><span>${d.experience_years} years experience</span><b>${money(d.consultation_fee)}</b></div>
    <button class="btn primary book-doctor" data-id="${d.id}" data-name="${esc(docName(d.full_name))}">View slots & book →</button>
   </div>
  </article>`).join('') : empty('No verified doctors found');
}

async function openBookingModal(doctorId, doctorTitle){
 document.getElementById('booking-modal')?.remove();
 const modal = document.createElement('div');
 modal.id = 'booking-modal';
 modal.className = 'ms-modal';
 modal.setAttribute('role', 'dialog');
 modal.setAttribute('aria-modal', 'true');
 modal.innerHTML = `<div class="ms-modal-box booking-modal-box">
  <button type="button" class="ms-modal-close" id="booking-close" aria-label="Close">×</button>
  <span class="eyebrow">BOOK CONSULTATION</span>
  <h3>${esc(doctorTitle)}</h3>
  <div id="booking-body" class="booking-body"><p class="muted">Loading available slots…</p></div>
 </div>`;
 document.body.appendChild(modal);
 const close = () => modal.remove();
 $('#booking-close', modal).onclick = close;
 modal.onclick = (e) => { if (e.target === modal) close(); };

 try {
  const data = await api(`/api/doctors/${doctorId}/slots`);
  const dates = data.dates || [];
  if (!dates.length) {
   $('#booking-body', modal).innerHTML = `${empty('No available slots in the next 7 days')}<button type="button" class="btn secondary full" id="booking-done">Close</button>`;
   $('#booking-done', modal).onclick = close;
   return;
  }

  let activeDateIdx = 0;
  let selectedSlot = dates[0].slots[0] || null;
  const fmtTabDate = (iso) => new Date(`${iso}T00:00:00`).toLocaleDateString([], { weekday:'short', month:'short', day:'numeric' });
  const modeLabel = (m) => m === 'both' ? 'Online / In person' : m === 'offline' ? 'In person' : 'Online';

  const renderBookingForm = () => {
   const currentDay = dates[activeDateIdx] || dates[0];
   const slots = currentDay.slots || [];
   if (!selectedSlot || !slots.some(s => s.scheduled_at === selectedSlot.scheduled_at)) {
    selectedSlot = slots[0] || null;
   }
   const allowedModes = selectedSlot?.mode === 'both' ? ['online', 'offline'] : [selectedSlot?.mode || 'online'];
   $('#booking-body', modal).innerHTML = `
    <div class="booking-section">
     <div class="booking-label">1. Select date</div>
     <div class="slot-date-tabs">
      ${dates.map((d, i) => `<button type="button" class="slot-date-tab ${i===activeDateIdx?'active':''}" data-date-idx="${i}">${esc(fmtTabDate(d.date))}</button>`).join('')}
     </div>
    </div>
    <div class="booking-section">
     <div class="booking-label">2. Select time slot (${slots.length} available)</div>
     <div class="slot-grid">
      ${slots.map(s => `<button type="button" class="slot-chip ${selectedSlot?.scheduled_at===s.scheduled_at?'active':''}" data-slot="${esc(s.scheduled_at)}">
       <b>${esc(s.time_label)}</b>
       <small>${esc(modeLabel(s.mode))}</small>
      </button>`).join('')}
     </div>
    </div>
    <form id="booking-confirm-form" class="form-card booking-form">
     <label>Consultation mode
      <select name="mode">
       ${allowedModes.map(m => `<option value="${m}">${m==='offline'?'In person':'Online'}</option>`).join('')}
      </select>
     </label>
     <label>Reason for visit
      <input name="reason" type="text" value="Maternal health consultation" placeholder="Routine check-up, report review, or symptoms"/>
     </label>
     <label class="check">
      <input type="checkbox" name="grant_consent" checked/>
      Allow ${esc(doctorTitle)} to view my shared medical records
     </label>
     <div class="booking-actions">
      <button type="button" class="btn secondary" id="booking-cancel">Cancel</button>
      <button type="submit" class="btn primary" id="booking-submit" ${selectedSlot?'':'disabled'}>Confirm booking →</button>
     </div>
    </form>`;

   modal.querySelectorAll('[data-date-idx]').forEach(btn => {
    btn.onclick = () => {
     activeDateIdx = Number(btn.dataset.dateIdx);
     selectedSlot = dates[activeDateIdx]?.slots?.[0] || null;
     renderBookingForm();
    };
   });
   modal.querySelectorAll('[data-slot]').forEach(btn => {
    btn.onclick = () => {
     selectedSlot = slots.find(s => s.scheduled_at === btn.dataset.slot) || null;
     renderBookingForm();
    };
   });
   $('#booking-cancel', modal).onclick = close;
   $('#booking-confirm-form', modal).onsubmit = async (ev) => {
    ev.preventDefault();
    if (!selectedSlot) return;
    const submitBtn = $('#booking-submit', modal);
    submitBtn.disabled = true;
    submitBtn.textContent = 'Booking…';
    const f = new FormData(ev.target);
    try {
     await api('/api/appointments', {
      method: 'POST',
      body: {
       doctor_id: Number(doctorId),
       scheduled_at: selectedSlot.scheduled_at,
       mode: f.get('mode') || 'online',
       reason: String(f.get('reason') || '').trim() || 'Maternal health consultation',
       grant_consent: Boolean(f.get('grant_consent')),
      },
     });
     close();
     notify('Appointment request submitted');
     state.page = 'appointments';
     await render();
    } catch (err) {
     notify(err.message, 'error');
     submitBtn.disabled = false;
     submitBtn.textContent = 'Confirm booking →';
    }
   };
  };

  renderBookingForm();
 } catch (err) {
  $('#booking-body', modal).innerHTML = `<div class="alert error">${esc(err.message)}</div><button type="button" class="btn secondary full" id="booking-err-close">Close</button>`;
  $('#booking-err-close', modal).onclick = close;
 }
}

async function appointmentsPage(){const role=state.user.role,rows=await api(role==='doctor'?'/api/doctor/appointments':'/api/appointments/my');return `<div class="page-intro"><p>${role==='doctor'?'Review appointment requests and manage consultations.':'Manage your upcoming and previous doctor visits.'}</p></div>${card('Appointment list',rows.length?`<div class="table-wrap"><table><thead><tr><th>${role==='doctor'?'Patient':'Doctor'}</th><th>Date & time</th><th>Mode</th><th>Status</th><th>Action</th></tr></thead><tbody>${rows.map(a=>`<tr><td><b>${esc(role==='doctor'?a.patient_name:docName(a.doctor_name))}</b><small>${esc(a.specialization||'')}</small></td><td>${fmtDate(a.scheduled_at)}</td><td>${esc(a.mode)}</td><td><span class="badge ${a.status==='accepted'?'green':a.status==='pending'?'amber':'neutral'}">${esc(a.status)}</span></td><td>${role==='doctor'&&a.status==='pending'?`<button class="btn tiny accept-appt" data-id="${a.id}">Accept</button> <button class="btn tiny danger reject-appt" data-id="${a.id}">Decline</button>`:role==='patient'&&['pending','accepted'].includes(a.status)?`<button class="btn tiny danger cancel-appt" data-id="${a.id}">Cancel</button>`:'—'}</td></tr>`).join('')}</tbody></table></div>`:empty('No appointments yet'))}`}
const ALLERGY_OPTIONS = ['Carrot', 'Peanut', 'Milk', 'Egg', 'Soy', 'Wheat', 'Tree Nuts', 'Fish', 'Shellfish', 'Sesame'];

function fmtTime12(hhmm='08:00'){
 const [hStr, mStr='00'] = String(hhmm).split(':');
 const h = Number(hStr);
 const ampm = h >= 12 ? 'PM' : 'AM';
 const h12 = h % 12 || 12;
 return `${h12}:${mStr.padStart(2,'0')} ${ampm}`;
}

function mealIllustrationSvg(kind){
 if (kind === 'breakfast') {
  return `<svg class="meal-plate-svg" viewBox="0 0 84 64" fill="none" aria-hidden="true">
   <ellipse cx="42" cy="40" rx="34" ry="18" fill="#f1ece1" stroke="#e0d6c2" stroke-width="1.5"/>
   <ellipse cx="42" cy="39" rx="26" ry="13" fill="#fffdf8"/>
   <ellipse cx="35" cy="38" rx="13" ry="8" fill="#f3c64f" stroke="#d99f26" stroke-width="1.2"/>
   <ellipse cx="47" cy="41" rx="12" ry="7" fill="#f6d265" stroke="#d99f26" stroke-width="1.2"/>
   <circle cx="56" cy="27" r="9" fill="#5aa469" stroke="#3f854d" stroke-width="1.2"/>
   <circle cx="56" cy="27" r="5" fill="#7ec879"/>
  </svg>`;
 }
 if (kind === 'lunch') {
  return `<svg class="meal-plate-svg" viewBox="0 0 84 64" fill="none" aria-hidden="true">
   <ellipse cx="36" cy="39" rx="26" ry="17" fill="#edf4ef" stroke="#cfe3d5" stroke-width="1.5"/>
   <ellipse cx="36" cy="38" rx="20" ry="13" fill="#3a7d44"/>
   <rect x="27" y="32" width="6" height="6" rx="1.5" fill="#fff6d6"/>
   <rect x="37" y="34" width="6" height="6" rx="1.5" fill="#fff6d6"/>
   <rect x="31" y="40" width="6" height="6" rx="1.5" fill="#fff6d6"/>
   <ellipse cx="62" cy="42" rx="15" ry="10" fill="#d9b37c" stroke="#be9254" stroke-width="1.2"/>
   <ellipse cx="66" cy="44" rx="13" ry="8.5" fill="#e6c48e" stroke="#be9254" stroke-width="1.2"/>
  </svg>`;
 }
 return `<svg class="meal-plate-svg" viewBox="0 0 84 64" fill="none" aria-hidden="true">
  <ellipse cx="36" cy="40" rx="26" ry="17" fill="#f5eef2" stroke="#e4cfd9" stroke-width="1.5"/>
  <ellipse cx="36" cy="39" rx="20" ry="13" fill="#f4ca52"/>
  <circle cx="32" cy="37" r="2.2" fill="#5d9e59"/>
  <circle cx="40" cy="40" r="2" fill="#d97b48"/>
  <circle cx="35" cy="43" r="1.8" fill="#5d9e59"/>
  <ellipse cx="66" cy="43" rx="12" ry="9" fill="#f2eef5" stroke="#dcd4e3" stroke-width="1.2"/>
  <ellipse cx="66" cy="42" rx="9" ry="6" fill="#ffffff"/>
 </svg>`;
}

function nutritionBannerSvg(){
 return `<svg class="nut-bowl-svg" viewBox="0 0 110 92" fill="none" aria-hidden="true">
  <ellipse cx="55" cy="76" rx="34" ry="8" fill="rgba(26, 108, 86, 0.12)"/>
  <path d="M18 44c0 20 16 32 37 32s37-12 37-32H18z" fill="#d89b56" stroke="#b97b38" stroke-width="1.5"/>
  <ellipse cx="55" cy="44" rx="37" ry="12" fill="#f8eed6" stroke="#c78a47" stroke-width="1.5"/>
  <circle cx="38" cy="40" r="9" fill="#63b36e"/>
  <circle cx="56" cy="37" r="10" fill="#fce8b2"/>
  <circle cx="71" cy="42" r="8" fill="#e65a6e"/>
  <circle cx="49" cy="44" r="3" fill="#3a2d4c"/>
  <circle cx="62" cy="45" r="2.6" fill="#3a2d4c"/>
  <path d="M40 31c2-5 7-8 12-7" stroke="#459356" stroke-width="2.5" stroke-linecap="round"/>
 </svg>`;
}

function nutritionMotherSvg(){
 return `<svg class="nut-mom-svg" viewBox="0 0 180 120" fill="none" aria-hidden="true">
  <path d="M14 118c10-22 24-38 38-52" stroke="#9ac9b4" stroke-width="2.5" stroke-linecap="round"/>
  <ellipse cx="26" cy="95" rx="10" ry="5" transform="rotate(-35 26 95)" fill="#a8d5c0"/>
  <ellipse cx="42" cy="84" rx="9" ry="4.5" transform="rotate(20 42 84)" fill="#8fc3ab"/>
  <path d="M150 118c6-18 14-34 22-48" stroke="#9ac9b4" stroke-width="2.5" stroke-linecap="round"/>
  <ellipse cx="158" cy="92" rx="9" ry="4.5" transform="rotate(-25 158 92)" fill="#a8d5c0"/>
  <path d="M98 18c-13 0-22 10-22 23 0 8 4 14 9 18-11 7-18 22-18 42v17h62v-17c0-18-6-32-16-40 4-4 7-10 7-17 0-14-9-26-22-26z" fill="#6d4c41"/>
  <circle cx="96" cy="38" r="14" fill="#f4c2a1"/>
  <path d="M84 35c3-8 14-12 23-6" stroke="#5a3d33" stroke-width="4" stroke-linecap="round"/>
  <path d="M81 58c-5 12-7 32-5 60h42c2-16-2-32-11-43-6-7-10-12-13-17H81z" fill="#f6a8c0"/>
  <path d="M78 72c12 8 24 14 26 24-8 6-18 4-25-4" fill="#f4c2a1"/>
  <path d="M36 42c-3-6-11-6-13 1-2 6 6 13 13 18 7-5 15-12 13-18-2-7-10-7-13-1z" stroke="#f08aa7" stroke-width="2" fill="rgba(246,168,192,0.28)"/>
 </svg>`;
}

function initMedicineScheduler(){
 if (window.__msMedInterval) clearInterval(window.__msMedInterval);
 window.__msMedInterval = setInterval(() => {
  const list = state.medReminders || [];
  if (!list.length) return;
  const now = new Date();
  const hhmm = `${String(now.getHours()).padStart(2,'0')}:${String(now.getMinutes()).padStart(2,'0')}`;
  const dayKey = now.toISOString().slice(0,10);
  state.firedMeds = state.firedMeds || {};
  for (const r of list) {
   if (!r.enabled || r.reminder_time !== hhmm) continue;
   const key = `${r.id}_${dayKey}_${hhmm}`;
   if (state.firedMeds[key]) continue;
   state.firedMeds[key] = true;
   const msg = `Time for ${r.medicine_name}${r.dosage ? ` (${r.dosage})` : ''}`;
   notify(`💊 ${msg}`);
   if (typeof Notification !== 'undefined' && Notification.permission === 'granted') {
    try { new Notification('MomSafe AI Medicine Reminder', { body: msg }); } catch {}
   }
  }
 }, 20000);
}

async function nutritionPage(){
 const d = await api('/api/nutrition/overview');
 const pref = ['veg','non-veg','vegan'].includes(d.diet_preference) ? d.diet_preference : 'veg';
 state.nutritionDiet = pref;
 state.nutritionAllergies = Array.isArray(d.allergies_list) ? [...d.allergies_list] : (d.allergies ? d.allergies.split(',').map(s=>s.trim()).filter(Boolean) : []);
 state.nutritionPlan = d.plan?.meals || null;
 state.nutritionError = null;
 state.medReminders = d.medicine_reminders || [];
 initMedicineScheduler();

 return `<div class="nut-page">
  <div class="nut-subtitle-top">Personalized nutrition, meal plans and medicine reminders for a healthy pregnancy.</div>
  ${d.plan?.restrictions ? `<div class="alert amber"><b>Clinician dietary restriction:</b> ${esc(d.plan.restrictions)}</div>` : ''}

  <section class="nut-hero">
   <div class="nut-hero-left">
    ${nutritionBannerSvg()}
    <div>
     <h2>Plan Your Daily Meals</h2>
     <p>Get safe, balanced and pregnancy-friendly meal suggestions based on your diet and allergies.</p>
    </div>
   </div>
   <div class="nut-hero-right">${nutritionMotherSvg()}</div>
  </section>

  <section class="nut-card">
   <div class="nut-card-head">
    <span class="nut-head-icon green">♨</span>
    <h3>Generate a Meal Plan</h3>
   </div>
   <form id="meal-generate" class="nut-gen-form">
    <div class="nut-field">
     <label for="nut-diet">Diet Preference</label>
     <select id="nut-diet" name="diet_preference" class="nut-select">
      <option value="veg" ${pref==='veg'?'selected':''}>Vegetarian</option>
      <option value="non-veg" ${pref==='non-veg'?'selected':''}>Non-Vegetarian</option>
      <option value="vegan" ${pref==='vegan'?'selected':''}>Vegan</option>
     </select>
    </div>
    <div class="nut-field">
     <label>Food Allergies <span class="nut-label-note">(Won't include in your meals)</span></label>
     <div class="nut-allergy-box" id="allergy-box">
      <div class="nut-allergy-tags" id="allergy-tags"></div>
      <select id="allergy-picker" class="nut-allergy-select" aria-label="Add food allergy">
       <option value="">+ Add allergy…</option>
       ${ALLERGY_OPTIONS.map(a=>`<option value="${esc(a)}">${esc(a)}</option>`).join('')}
       <option value="__custom__">+ Custom allergy…</option>
      </select>
     </div>
     <div id="custom-allergy-row" class="nut-custom-allergy hidden">
      <input type="text" id="custom-allergy-input" placeholder="Type allergen (e.g. Sesame)" maxlength="40"/>
      <button type="button" class="btn tiny" id="custom-allergy-add">Add</button>
     </div>
    </div>
    <div class="nut-gen-action">
     <button class="nut-gen-btn" type="submit" id="gen-meal-btn">✦ Generate Meal Plan</button>
    </div>
   </form>
  </section>

  <section class="nut-card" id="daily-meal-card">
   <div class="nut-card-head">
    <span class="nut-head-icon green">▦</span>
    <h3>Your Daily Meal Plan</h3>
   </div>
   <div id="meal-plan">${mealPlanCards(state.nutritionPlan)}</div>
   <div class="nut-avoid-bar" id="foods-to-avoid-bar">${foodsToAvoidMarkup(state.nutritionAllergies)}</div>
  </section>

  <section class="nut-card nut-med-card" id="medicine-reminder-card">
   <div class="nut-med-left">
    <div class="nut-med-bottle" aria-hidden="true">
     <svg width="46" height="54" viewBox="0 0 46 54" fill="none">
      <rect x="13" y="4" width="20" height="7" rx="2.5" fill="#f7b7c8"/>
      <rect x="8" y="12" width="30" height="36" rx="7" fill="#fde3ea" stroke="#f3a8bd" stroke-width="1.5"/>
      <rect x="15" y="21" width="16" height="16" rx="4" fill="#fff"/>
      <path d="M23 25v8M19 29h8" stroke="#ec5a82" stroke-width="2.3" stroke-linecap="round"/>
      <ellipse cx="38" cy="46" rx="6" ry="3.5" transform="rotate(-28 38 46)" fill="#f68ca8"/>
     </svg>
    </div>
    <div>
     <h3>Medicine Reminder</h3>
     <p>Never miss your important pregnancy supplements.</p>
     <small class="nut-med-note">Sample entries shown — configure medicines, dosages &amp; timings per your clinician’s prescription.</small>
    </div>
   </div>
   <div class="nut-med-list" id="medicine-reminder-list">${medicineListMarkup(state.medReminders)}</div>
   <div class="nut-med-actions">
    <button type="button" class="nut-add-med-btn" id="add-med-btn">+ Add Reminder</button>
   </div>
  </section>

  <div class="nut-tip-banner">
   <span class="nut-tip-icon">ⓘ</span>
   <span><b>Tip:</b> Include iron, folic acid, calcium and protein-rich foods. Stay hydrated and eat fresh, home-cooked meals.</span>
  </div>
 </div>`;
}

function allergyTagsMarkup(list){
 return list.length
  ? list.map(a => `<span class="nut-tag">${esc(a)} <button type="button" class="nut-tag-x" data-remove-allergy="${esc(a)}" aria-label="Remove ${esc(a)}">×</button></span>`).join('')
  : `<span class="nut-allergy-empty">None selected</span>`;
}

function foodsToAvoidMarkup(list){
 return `<span class="nut-avoid-title"><span class="nut-avoid-icon">⊘</span> Foods to Avoid (Allergies):</span>
  <div class="nut-avoid-pills">
   ${list.length ? list.map(a => `<span class="nut-avoid-pill">${esc(a)}</span>`).join('') : '<span class="nut-avoid-none">No allergies selected</span>'}
  </div>`;
}

function mealPlanCards(p, loading=false, errMsg=''){
 if (loading) {
  return `<div class="nut-meals-grid">${['breakfast','lunch','dinner'].map(slot => `
   <div class="nut-meal-card ${slot} loading">
    <div class="nut-meal-top"><span class="nut-meal-title">${slot[0].toUpperCase()+slot.slice(1)}</span></div>
    <div class="nut-skeleton-line"></div>
    <div class="nut-skeleton-line short"></div>
   </div>`).join('')}</div>`;
 }
 if (errMsg) {
  return `<div class="alert error nut-err-box"><b>Could not generate meal plan:</b> ${esc(errMsg)}</div>`;
 }
 if (!p) {
  return `<div class="empty nut-empty"><span>✦</span><b>Ready when you are</b><small>Choose your diet preference and allergies above, then click <b>Generate Meal Plan</b>.</small></div>`;
 }
 const slots = [
  ['breakfast', 'Breakfast', '☀'],
  ['lunch', 'Lunch', '◓'],
  ['dinner', 'Dinner', '♨'],
 ];
 return `<div class="nut-meals-grid">
  ${slots.map(([key, label, ic]) => {
   const m = p[key] || {};
   const items = Array.isArray(m.items) ? m.items : [];
   const title = m.name || items.slice(0, 2).join(' + ') || `${label} suggestion`;
   const kcal = m.approx_calories || 380;
   return `<article class="nut-meal-card ${key}">
    <div class="nut-meal-top">
     <span class="nut-meal-badge ${key}">${ic}</span>
     <h4>${label}</h4>
    </div>
    <div class="nut-meal-body">
     ${mealIllustrationSvg(key)}
     <div class="nut-meal-info">
      <div class="nut-meal-name">${esc(title)}</div>
      ${items.length ? `<div class="nut-meal-ing">${esc(items.join(', '))}</div>` : ''}
      <span class="nut-kcal-pill">🔥 ~ ${esc(kcal)} Kcal</span>
     </div>
    </div>
   </article>`;
  }).join('')}
 </div>`;
}

function medicineListMarkup(rows){
 if (!rows.length) {
  return `<div class="nut-med-empty">No medicine reminders yet. Click <b>+ Add Reminder</b> to add your clinician-prescribed schedule.</div>`;
 }
 return rows.map(r => `
  <div class="nut-med-row ${r.enabled ? '' : 'disabled'}" data-med-id="${r.id}">
   <div class="nut-med-name">
    <span class="nut-pill-icon">💊</span>
    <div>
     <b>${esc(r.medicine_name)}${r.dosage ? ` <span class="nut-med-dosage">(${esc(r.dosage)})</span>` : ''}</b>
     ${r.is_demo ? '<small class="nut-demo-tag">Sample schedule</small>' : ''}
    </div>
   </div>
   <div class="nut-med-time">◷ ${esc(fmtTime12(r.reminder_time))}</div>
   <div class="nut-med-controls">
    <label class="nut-switch" title="${r.enabled ? 'Disable' : 'Enable'} reminder">
     <input type="checkbox" class="med-toggle-input" data-id="${r.id}" ${r.enabled ? 'checked' : ''}/>
     <span class="nut-slider"></span>
    </label>
    <button type="button" class="nut-icon-btn edit-med-btn" data-id="${r.id}" title="Edit reminder" aria-label="Edit ${esc(r.medicine_name)}">✎</button>
    <button type="button" class="nut-icon-btn danger delete-med-btn" data-id="${r.id}" title="Delete reminder" aria-label="Delete ${esc(r.medicine_name)}">✕</button>
   </div>
  </div>`).join('');
}

function openMedicineModal(existing=null){
 document.getElementById('med-modal')?.remove();
 const modal = document.createElement('div');
 modal.id = 'med-modal';
 modal.className = 'ms-modal';
 modal.setAttribute('role', 'dialog');
 modal.setAttribute('aria-modal', 'true');
 modal.innerHTML = `<div class="ms-modal-box booking-modal-box">
  <button type="button" class="ms-modal-close" id="med-modal-close" aria-label="Close">×</button>
  <span class="eyebrow">MEDICINE REMINDER</span>
  <h3>${existing ? 'Edit Medicine Reminder' : 'Add Medicine Reminder'}</h3>
  <form id="med-reminder-form" class="form-card">
   <label>Medicine name
    <input name="medicine_name" required minlength="2" maxlength="120" value="${esc(existing?.medicine_name || '')}" placeholder="e.g. Folic Acid"/>
   </label>
   <label>Dosage
    <input name="dosage" maxlength="80" value="${esc(existing?.dosage || '')}" placeholder="e.g. 400 mcg or 1 tablet"/>
   </label>
   <label>Reminder time
    <input name="reminder_time" type="time" required value="${esc(existing?.reminder_time || '08:00')}"/>
   </label>
   <label class="check">
    <input type="checkbox" name="enabled" ${existing ? (existing.enabled ? 'checked' : '') : 'checked'}/>
    Enable reminder notifications
   </label>
   <small class="muted">Configure medicines, dosages, and timings according to your clinician’s prescription.</small>
   <div class="booking-actions">
    <button type="button" class="btn secondary" id="med-modal-cancel">Cancel</button>
    <button type="submit" class="btn primary" id="med-modal-save">${existing ? 'Save changes' : 'Add reminder'}</button>
   </div>
  </form>
 </div>`;
 document.body.appendChild(modal);
 const close = () => modal.remove();
 $('#med-modal-close', modal).onclick = close;
 $('#med-modal-cancel', modal).onclick = close;
 modal.onclick = (e) => { if (e.target === modal) close(); };

 $('#med-reminder-form', modal).onsubmit = async (ev) => {
  ev.preventDefault();
  const f = new FormData(ev.target);
  const name = String(f.get('medicine_name') || '').trim();
  const dosage = String(f.get('dosage') || '').trim() || null;
  const rtime = String(f.get('reminder_time') || '').trim();
  const enabled = Boolean(f.get('enabled'));
  if (name.length < 2) { notify('Medicine name must be at least 2 characters.', 'error'); return; }
  if (!rtime) { notify('Please choose a reminder time.', 'error'); return; }

  const dup = (state.medReminders || []).some(r =>
   r.id !== existing?.id &&
   r.medicine_name.trim().toLowerCase() === name.toLowerCase() &&
   r.reminder_time === rtime
  );
  if (dup) { notify('A reminder for this medicine at this time already exists.', 'error'); return; }

  if (enabled && typeof Notification !== 'undefined' && Notification.permission === 'default') {
   try { await Notification.requestPermission(); } catch {}
  }

  const saveBtn = $('#med-modal-save', modal);
  saveBtn.disabled = true;
  try {
   if (existing) {
    const updated = await api(`/api/nutrition/medicine-reminders/${existing.id}`, {
     method: 'PUT',
     body: { medicine_name: name, dosage, reminder_time: rtime, enabled },
    });
    state.medReminders = (state.medReminders || []).map(r => r.id === existing.id ? updated : r).sort((a,b) => a.reminder_time.localeCompare(b.reminder_time));
    notify('Medicine reminder updated');
   } else {
    const created = await api('/api/nutrition/medicine-reminders', {
     method: 'POST',
     body: { medicine_name: name, dosage, reminder_time: rtime, enabled },
    });
    state.medReminders = [...(state.medReminders || []), created].sort((a,b) => a.reminder_time.localeCompare(b.reminder_time));
    notify('Medicine reminder added');
   }
   const listEl = $('#medicine-reminder-list');
   if (listEl) listEl.innerHTML = medicineListMarkup(state.medReminders);
   close();
  } catch (err) {
   notify(err.message, 'error');
   saveBtn.disabled = false;
  }
 };
}
async function exercisePage(){const d=await api('/api/exercise/overview');return `<div class="page-intro"><p>Gentle activity ideas are filtered using your care settings. Follow your clinician’s restrictions.</p></div><div class="stats">${stat('Today’s activity',`${d.today_minutes||0} min`,`Goal ${d.daily_minutes_goal||20} min`,'⌁')}${stat('This week',`${(d.weekly_progress||[]).reduce((s,x)=>s+x.minutes,0)} min`,'Recorded activity','◷')}${stat('Suggested activities',(d.recommendations||[]).length,'Based on available care settings','♡')}</div>${d.safety_notes?.length?`<div class="alert amber">${d.safety_notes.map(esc).join('<br/>')}</div>`:''}<div class="activity-grid">${(d.recommendations||[]).map(a=>`<article class="activity-card"><span class="badge neutral">${esc(a.category)}</span><h3>${esc(a.title)}</h3><p>${esc(a.benefits)}</p><small>${a.duration_minutes} min · ${esc(a.intensity)}</small><details><summary>View guidance</summary><ol>${(a.steps||[]).map(s=>`<li>${esc(s)}</li>`).join('')}</ol></details><button class="btn secondary log-activity" data-id="${esc(a.category)}" data-title="${esc(a.title)}" data-duration="${a.duration_minutes}">Log activity</button></article>`).join('')||empty('No activities available. Check with your doctor.')}</div><p class="disclaimer">${esc(d.disclaimer||'Stop exercising and contact your doctor if you experience concerning symptoms.')}</p>`}
async function wearablesPage(){const [connections,metrics]=await Promise.all([api('/api/wearables/connections'),api('/api/wearables/metrics?days=14')]);const latest=metrics.snapshot||{};return `<div class="page-intro"><p>Connect a supported health platform or preview the dashboard with clearly labelled sample data.</p></div><div class="stats">${stat('Steps today',latest.steps??'—','Wearable reading','⌁')}${stat('Sleep',latest.sleep_hours!=null?`${latest.sleep_hours} h`:'—','Last recorded','☾')}${stat('Heart rate',latest.heart_rate?`${latest.heart_rate} bpm`:'—','Device estimate','♡')}${stat('Active minutes',latest.active_minutes??'—','Last recorded','◷')}</div><div class="device-grid">${connections.map(c=>`<article class="device-card"><div class="device-icon">◷</div><h3>${esc(c.display_name)}</h3><p>${esc(c.platform)}</p><span class="badge ${c.status==='connected'?'green':'neutral'}">${esc(c.status)}${c.is_demo_mode?' · Demo data':''}</span><small>${esc(c.architecture)}</small><div class="device-actions">${c.status==='connected'?`<button class="btn secondary disconnect-device" data-provider="${c.provider}">Disconnect</button>`:`<button class="btn secondary connect-device" data-provider="${c.provider}">Connect</button>`}</div></article>`).join('')}</div><div class="card"><div class="card-title">14-day health trends</div><div class="metric-grid">${(metrics.monthly||[]).slice(-5).map(m=>`<div class="metric"><b>${fmtDay(m.date)}</b><strong>${esc(m.steps||0)} steps</strong><small>${esc(m.sleep_hours||0)} h sleep · ${esc(m.heart_rate??'—')} bpm</small></div>`).join('')||empty('No wearable metrics yet')}</div><div class="chart-bars">${(metrics.monthly||[]).slice(-14).map(d=>`<div title="${esc(d.date)}: ${d.steps||0} steps"><i style="height:${Math.max(4,Math.min(100,(d.steps||0)/100))}%"></i><small>${new Date(d.date).getDate()}</small></div>`).join('')}</div></div><div class="alert info">Real smartwatch data requires an Android Health Connect or iOS HealthKit companion integration. Demo sync creates clearly labelled sample data only.</div><button class="btn secondary" id="demo-sync">Preview with demo data (14 days)</button>`}
async function trackerPage(){const d=await api('/api/patient/tracker');return `<div class="page-intro"><p>Your pregnancy milestones, reminders and care timeline.</p></div><div class="hero-strip"><div><span class="eyebrow">CURRENT STAGE</span><h3>${esc(d.pregnancy?.stage||'Your journey')}</h3><p>${esc(d.pregnancy?.milestone||'Keep your care information up to date.')}</p></div><div class="progress-ring"><b>${d.pregnancy?.progress_pct??0}%</b><small>progress</small></div></div><div class="grid-two">${card('Journey milestones',(d.milestones||[]).length?`<div class="timeline">${d.milestones.map(m=>`<div class="timeline-row"><i></i><div><b>${esc(m.title)}</b><small>${fmtDay(m.estimated_date)}</small></div><span class="badge ${m.status==='completed'?'green':m.status==='current'?'amber':'neutral'}">${esc(m.status)}</span></div>`).join('')}</div>`:empty('Milestones will appear when pregnancy dates are available'))}${card('Care reminders',`<form id="reminder-form" class="stack">${field('Reminder','message','text','e.g. Prenatal check-up','required')}${field('Date and time','remind_at','datetime-local','','required')}<button class="btn secondary">Add reminder</button></form>`)}</div>`}
async function postpartumPage(){const d=await api('/api/postpartum/overview');return `<div class="page-intro"><p>Support for recovery, feeding, rest and follow-up care after delivery.</p></div><div class="stats">${stat('Days postpartum',d.postpartum_days??'—','Since delivery','♡')}${stat('Check-ins',d.summary?.total_checkins||0,'Recorded check-ins','✓')}${stat('Average sleep',d.summary?.avg_sleep_hours!=null?`${d.summary.avg_sleep_hours} h`:'—','Recent check-ins','☾')}${stat('Average mood',d.summary?.avg_mood??'—','Scale 1–5','✦')}</div><div class="grid-two"><form id="delivery-date-form" class="card form-card"><div class="card-title">Delivery details</div>${field('Delivery date','delivery_date','date',d.delivery_date||'','required')}<button class="btn secondary">Save delivery date</button><small class="muted">Used to calculate postpartum milestones.</small></form><form id="postpartum-form" class="card form-card"><div class="card-title">Daily recovery check-in</div><label>Mood (1–5)<input name="mood_score" type="number" min="1" max="5" value="4" required/></label><label>Pain level (1–5)<input name="pain_level" type="number" min="1" max="5" value="1" required/></label><label>Sleep hours<input name="sleep_hours" type="number" min="0" max="24" step="0.5" value="7" required/></label><label>Bleeding<select name="bleeding_level"><option>none</option><option selected>light</option><option>moderate</option><option>heavy</option></select></label><label>Hydration (ml)<input name="hydration_ml" type="number" min="0" max="8000"/></label><label>Notes<textarea name="notes" rows="2"></textarea></label><button class="btn primary">Save check-in</button></form></div><div class="grid-two">${card('Recent check-ins',(d.checkins||[]).length?`<div class="list">${d.checkins.map(c=>`<div class="list-row"><div><b>${fmtDay(c.recorded_on)}</b><small>Mood ${c.mood_score}/5 · Pain ${c.pain_level}/5 · Sleep ${c.sleep_hours} h</small><p>${esc(c.notes||'')}</p></div></div>`).join('')}</div>`:empty('No recovery check-ins yet'))}${card('Breastfeeding education',(d.breastfeeding_education||[]).map(x=>`<div class="list-row"><div><b>${esc(x.title)}</b><p>${esc(x.summary)}</p></div></div>`).join('')||empty('No education content available'))}</div><div class="card"><div class="card-title">Postpartum nutrition guidance</div><ul>${(d.nutrition_guidance||[]).map(x=>`<li class="muted">${esc(x)}</li>`).join('')}</ul></div><div class="alert amber">${esc(d.red_flag_notice||'Seek medical care for urgent symptoms.')}</div>`}
async function alertsPage(){const doctor=state.user.role==='doctor';const d=await api(doctor?'/api/doctor/alerts':'/api/ai/alerts');const screening=doctor?'':`<form id="danger-form" class="card form-card"><div class="card-title">Symptom check-in</div><p class="muted">Share symptoms or readings to receive immediate safety guidance. This does not replace emergency care.</p><div class="symptom-grid">${[['heavy_bleeding','Heavy vaginal bleeding'],['seizure','Seizure or fits'],['chest_breath','Chest pain or severe difficulty breathing'],['reduced_movement','Baby moving much less or not at all'],['severe_headache','Severe headache or vision changes'],['fluid_leak','Fluid leaking'],['abdominal_pain','Severe abdominal pain'],['fever','Fever'],['swelling','Sudden swelling of face or hands'],['vomiting','Persistent vomiting'],['urine','Burning or pain when passing urine'],['self_harm','Thoughts of self-harm']].map(([v,l])=>`<label class="check"><input type="checkbox" name="symptom_codes" value="${v}"/> ${l}</label>`).join('')}</div><label>Additional details<textarea name="description" rows="2" placeholder="Describe what you are experiencing"></textarea></label><div class="grid-two compact">${field('Systolic BP','systolic','number','e.g. 120')}${field('Diastolic BP','diastolic','number','e.g. 80')}${field('Temperature °C','temperature_c','number','e.g. 37.0')}</div><label>Language<select name="language"><option value="en">English</option><option value="te">Telugu</option><option value="hi">Hindi</option></select></label><button class="btn primary">Check symptoms</button></form>`;return `${screening}${card(doctor?'Patient health alerts':'Your health alerts',d.length?`<div class="list">${d.map(a=>`<div class="alert-row"><div><span class="badge ${a.severity==='emergency'?'red':a.severity==='urgent'?'amber':'neutral'}">${esc(a.severity)}</span><p>${esc(a.message)}</p><small>${fmtDate(a.created_at)}</small></div>${doctor?`<button class="btn tiny review-alert" data-id="${a.id}">Review</button>`:''}</div>`).join('')}</div>`:empty('No alerts to display'))}` }
async function availabilityPage(){const rows=await api('/api/doctor/availability');return `<div class="grid-two"><form id="availability-form" class="card form-card"><div class="card-title">Add availability</div><label>Day<select name="weekday">${['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'].map((d,i)=>`<option value="${i}">${d}</option>`).join('')}</select></label>${field('Start time','start_time','time','','required')}${field('End time','end_time','time','','required')}<label>Slot length<select name="slot_minutes"><option>15</option><option selected>30</option><option>45</option><option>60</option></select></label><label>Consultation mode<select name="mode"><option value="both">Online & in person</option><option value="online">Online</option><option value="offline">In person</option></select></label><button class="btn primary">Save availability</button></form>${card('Your schedules',rows.length?`<div class="list">${rows.map(r=>`<div class="list-row"><b>${['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'][r.weekday]} · ${r.start_time}–${r.end_time}</b><button class="btn tiny danger delete-availability" data-id="${r.id}">Remove</button></div>`).join('')}</div>`:empty('No availability configured'))}</div>`}
async function patientsPage(){const rows=await api('/api/doctor/patients');return card('Patients',rows.length?`<div class="list">${rows.map(p=>`<div class="list-row"><div><b>${esc(p.name)}</b><small>${esc(p.city||'')} · ${p.consent?'Records shared':'Records not shared'}</small></div><span class="badge ${p.consent?'green':'neutral'}">${p.consent?'Consent granted':'Limited access'}</span></div>`).join('')}</div>`:empty('No linked patients yet'))}
async function adminDoctorsPage(){const rows=await api('/api/admin/doctors');return card('Doctor verification',rows.length?`<div class="table-wrap"><table><thead><tr><th>Doctor</th><th>Specialization</th><th>Credentials</th><th>Status</th><th>Action</th></tr></thead><tbody>${rows.map(d=>`<tr><td><b>${esc(d.full_name)}</b><small>${esc(d.email)}</small></td><td>${esc(d.specialization)}</td><td>${esc(d.qualifications)}<small>${esc(d.license_number)}</small></td><td>${esc(d.verification_status)}</td><td>${d.verification_status==='pending'?`<button class="btn tiny approve-doctor" data-id="${d.id}" data-approve="true">Approve</button> <button class="btn tiny danger approve-doctor" data-id="${d.id}" data-approve="false">Reject</button>`:'—'}</td></tr>`).join('')}</tbody></table></div>`:empty('No doctors found'))}
async function adminUsersPage(){const rows=await api('/api/admin/users');return card('Registered users',`<div class="table-wrap"><table><thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Status</th><th>Action</th></tr></thead><tbody>${rows.map(u=>`<tr><td>${esc(u.full_name)}</td><td>${esc(u.email)}</td><td>${esc(u.role)}</td><td>${u.is_active?'Active':'Disabled'}</td><td><button class="btn tiny toggle-user" data-id="${u.id}" data-active="${!u.is_active}">${u.is_active?'Deactivate':'Activate'}</button></td></tr>`).join('')}</tbody></table></div>`)}
async function adminAppointmentsPage(){const rows=await api('/api/admin/appointments');return card('All appointments',rows.length?`<div class="table-wrap"><table><thead><tr><th>Patient</th><th>Doctor</th><th>When</th><th>Mode</th><th>Status</th></tr></thead><tbody>${rows.map(a=>`<tr><td>${esc(a.patient_name)}</td><td>${esc(a.doctor_name)}</td><td>${fmtDate(a.scheduled_at)}</td><td>${esc(a.mode)}</td><td>${esc(a.status)}</td></tr>`).join('')}</tbody></table></div>`:empty('No appointments yet'))}
async function render(){if(!state.token||!state.user){renderAuth();return}try{await api('/api/auth/me')}catch(e){logout();notify('Please sign in again','error');return}try{const content=await loadPage();$('#app').innerHTML=shell(content);bindPage()}catch(e){$('#app').innerHTML=shell(`<div class="alert error">${esc(e.message)}<br/><small>Check that the backend is running and your account has the correct role.</small></div>`);bindShell()}}
function bindShell(){document.querySelectorAll('[data-page]').forEach(b=>b.onclick=()=>{state.page=b.dataset.page;render()});$('#logout')?.addEventListener('click',logout)}
function bindPage(){bindShell();const on=(id,fn)=>$(id)?.addEventListener('submit',fn);const click=(sel,fn)=>document.querySelectorAll(sel).forEach(el=>el.addEventListener('click',fn));
 on('#report-upload',async e=>{
  e.preventDefault();
  const btn=$('#report-submit-btn'), prev=btn?.textContent||'Upload & analyze →';
  if(btn){ btn.disabled=true; btn.textContent='Analyzing report…'; }
  const f=new FormData(e.target);
  try{
   const created=await api('/api/ai/reports/upload',{method:'POST',body:f});
   notify('Report uploaded and analyzed');
   await render();
   if(created) openReportModal(created);
  }catch(x){
   notify(x.message,'error');
   if(btn){ btn.disabled=false; btn.textContent=prev; }
  }
 });
 $('#load-demo-report')?.addEventListener('click',async e=>{
  const btn=e.currentTarget;
  btn.disabled=true;
  try{
   const created=await api('/api/ai/reports/demo',{method:'POST'});
   notify('Sample prenatal report added');
   await render();
   if(created) openReportModal(created);
  }catch(x){
   notify(x.message,'error');
   btn.disabled=false;
  }
 });
 $('#reports-list')?.addEventListener('click',async e=>{
  const viewBtn=e.target.closest('.view-report');
  if(viewBtn){
   const rep=(state.reports||[]).find(r=>r.id===Number(viewBtn.dataset.id));
   if(rep) openReportModal(rep);
   return;
  }
  const shareBtn=e.target.closest('.share-report');
  if(shareBtn){
   try{
    await api(`/api/ai/reports/${shareBtn.dataset.id}/share?shared=${shareBtn.dataset.shared}`,{method:'PATCH'});
    notify('Sharing preference updated');
    await render();
   }catch(x){ notify(x.message,'error'); }
   return;
  }
  const delBtn=e.target.closest('.delete-report');
  if(delBtn){
   try{
    await api(`/api/ai/reports/${delBtn.dataset.id}`,{method:'DELETE'});
    notify('Report deleted');
    await render();
   }catch(x){ notify(x.message,'error'); }
  }
 });
 on('#chat-form',async e=>{e.preventDefault();const f=new FormData(e.target),q=f.get('question');state.chat.push({role:'user',text:q});state.chat.push({role:'assistant',text:'Thinking…'});render().then(()=>{});try{const out=await api('/api/ai/chat',{method:'POST',body:{question:q,language:f.get('language'),history:state.chat.slice(-8,-1)}});state.chat[state.chat.length-1]={role:'assistant',text:out.answer};}catch(x){state.chat[state.chat.length-1]={role:'assistant',text:x.message}}render()});
 document.querySelectorAll('.suggestion').forEach(b=>b.onclick=()=>{const input=$('#chat-form input[name="question"]');input.value=b.textContent;input.focus()});
 on('#doctor-search',async e=>{e.preventDefault();const f=new FormData(e.target),qs=new URLSearchParams();for(const k of ['q','city','mode'])if(f.get(k))qs.set(k,f.get(k));try{$('#doctor-results').innerHTML=doctorCards(await api('/api/doctors?'+qs))}catch(x){notify(x.message,'error')}});
 $('#doctor-results')?.addEventListener('click',e=>{const b=e.target.closest('.book-doctor');if(b)openBookingModal(b.dataset.id,b.dataset.name)});
 if ($('#meal-generate')) {
  const syncAllergyUI = () => {
   const tagsEl = $('#allergy-tags');
   const avoidEl = $('#foods-to-avoid-bar');
   const list = state.nutritionAllergies || [];
   if (tagsEl) tagsEl.innerHTML = allergyTagsMarkup(list);
   if (avoidEl) avoidEl.innerHTML = foodsToAvoidMarkup(list);
  };
  syncAllergyUI();

  const runMealGenerate = async (autoTriggered=false) => {
   const btn = $('#gen-meal-btn'), planEl = $('#meal-plan'), dietEl = $('#nut-diet');
   if (!planEl) return;
   const diet = dietEl?.value || 'veg';
   state.nutritionDiet = diet;
   const prevText = btn ? btn.textContent : '✦ Generate Meal Plan';
   if (btn) { btn.disabled = true; btn.textContent = 'Generating…'; }
   planEl.innerHTML = mealPlanCards(null, true);
   try {
    const d = await api('/api/nutrition/plan/generate', {
     method: 'POST',
     body: { diet_preference: diet, allergies: state.nutritionAllergies || [], language: 'en' },
    });
    state.nutritionPlan = d.meals;
    planEl.innerHTML = mealPlanCards(d.meals);
    if (!autoTriggered) notify('Meal plan generated');
   } catch (err) {
    planEl.innerHTML = mealPlanCards(null, false, err.message || 'Unable to generate meal plan right now.');
    notify(err.message, 'error');
   } finally {
    if (btn) { btn.disabled = false; btn.textContent = prevText; }
   }
  };

  const addAllergy = (val) => {
   const cleaned = String(val || '').trim();
   if (!cleaned) return;
   const list = state.nutritionAllergies || [];
   if (list.some(a => a.toLowerCase() === cleaned.toLowerCase())) {
    notify(`${cleaned} is already in your allergy list.`);
    return;
   }
   state.nutritionAllergies = [...list, cleaned];
   syncAllergyUI();
   if (state.nutritionPlan) runMealGenerate(true);
  };

  $('#meal-generate').addEventListener('submit', e => { e.preventDefault(); runMealGenerate(false); });
  $('#nut-diet')?.addEventListener('change', () => {
   if (state.nutritionPlan) runMealGenerate(true);
  });
  $('#allergy-picker')?.addEventListener('change', e => {
   const val = e.target.value;
   e.target.value = '';
   if (!val) return;
   if (val === '__custom__') {
    $('#custom-allergy-row')?.classList.remove('hidden');
    $('#custom-allergy-input')?.focus();
    return;
   }
   addAllergy(val);
  });
  $('#custom-allergy-add')?.addEventListener('click', () => {
   const inp = $('#custom-allergy-input');
   if (!inp) return;
   addAllergy(inp.value);
   inp.value = '';
   $('#custom-allergy-row')?.classList.add('hidden');
  });
  $('#custom-allergy-input')?.addEventListener('keydown', e => {
   if (e.key === 'Enter') {
    e.preventDefault();
    $('#custom-allergy-add')?.click();
   }
  });
  $('#allergy-tags')?.addEventListener('click', e => {
   const xBtn = e.target.closest('[data-remove-allergy]');
   if (!xBtn) return;
   const target = xBtn.dataset.removeAllergy;
   state.nutritionAllergies = (state.nutritionAllergies || []).filter(a => a !== target);
   syncAllergyUI();
   if (state.nutritionPlan) runMealGenerate(true);
  });
 }

 $('#medicine-reminder-card')?.addEventListener('click', async e => {
  if (e.target.closest('#add-med-btn')) {
   openMedicineModal(null);
   return;
  }
  const editBtn = e.target.closest('.edit-med-btn');
  if (editBtn) {
   const item = (state.medReminders || []).find(r => r.id === Number(editBtn.dataset.id));
   if (item) openMedicineModal(item);
   return;
  }
  const delBtn = e.target.closest('.delete-med-btn');
  if (delBtn) {
   const id = Number(delBtn.dataset.id);
   try {
    await api(`/api/nutrition/medicine-reminders/${id}`, { method: 'DELETE' });
    state.medReminders = (state.medReminders || []).filter(r => r.id !== id);
    const listEl = $('#medicine-reminder-list');
    if (listEl) listEl.innerHTML = medicineListMarkup(state.medReminders);
    notify('Reminder removed');
   } catch (err) {
    notify(err.message, 'error');
   }
  }
 });

 $('#medicine-reminder-card')?.addEventListener('change', async e => {
  const toggle = e.target.closest('.med-toggle-input');
  if (!toggle) return;
  const id = Number(toggle.dataset.id);
  const enabled = Boolean(toggle.checked);
  if (enabled && typeof Notification !== 'undefined' && Notification.permission === 'default') {
   try { await Notification.requestPermission(); } catch {}
  }
  try {
   const updated = await api(`/api/nutrition/medicine-reminders/${id}/toggle`, {
    method: 'PATCH',
    body: { enabled },
   });
   state.medReminders = (state.medReminders || []).map(r => r.id === id ? updated : r);
   const rowEl = toggle.closest('.nut-med-row');
   rowEl?.classList.toggle('disabled', !enabled);
   notify(enabled ? 'Reminder enabled' : 'Reminder paused');
  } catch (err) {
   toggle.checked = !enabled;
   notify(err.message, 'error');
  }
 });
 click('.log-activity',async e=>{const b=e.currentTarget;try{await api('/api/exercise/logs',{method:'POST',body:{activity_type:b.dataset.id,title:b.dataset.title,duration_minutes:Number(b.dataset.duration),intensity:'light'}});notify('Activity logged');render()}catch(x){notify(x.message,'error')}});
 click('.connect-device',async e=>{const provider=e.currentTarget.dataset.provider;if(!confirm('I consent to connect this health data source and share the selected measurements with MomSafe AI. Continue?'))return;try{const d=await api('/api/wearables/connect',{method:'POST',body:{provider,consent_given:true,permissions:['steps','distance','sleep','heart_rate','active_minutes'],demo_mode:false}});notify(`${d.display_name} connection created. Companion integration is required for real sync.`);render()}catch(x){notify(x.message,'error')}});
 click('.disconnect-device',async e=>{try{await api('/api/wearables/disconnect',{method:'POST',body:{provider:e.currentTarget.dataset.provider}});notify('Device disconnected');render()}catch(x){notify(x.message,'error')}});
 $('#demo-sync')?.addEventListener('click',async()=>{try{await api('/api/wearables/demo-sync',{method:'POST',body:{provider:'health_connect',days:14}});notify('Demo data added and labelled');render()}catch(x){notify(x.message,'error')}});
 on('#delivery-date-form',async e=>{e.preventDefault();const f=new FormData(e.target);try{await api('/api/postpartum/delivery-date',{method:'POST',body:{delivery_date:f.get('delivery_date')}});notify('Delivery date saved');render()}catch(x){notify(x.message,'error')}});
 on('#postpartum-form',async e=>{e.preventDefault();const f=new FormData(e.target);const body={mood_score:Number(f.get('mood_score')),pain_level:Number(f.get('pain_level')),sleep_hours:Number(f.get('sleep_hours')),bleeding_level:f.get('bleeding_level'),hydration_ml:f.get('hydration_ml')?Number(f.get('hydration_ml')):null,notes:f.get('notes')||null};try{await api('/api/postpartum/checkins',{method:'POST',body});notify('Check-in saved');render()}catch(x){notify(x.message,'error')}});
 on('#availability-form',async e=>{e.preventDefault();const f=new FormData(e.target);try{await api('/api/doctor/availability',{method:'POST',body:{weekday:Number(f.get('weekday')),start_time:f.get('start_time'),end_time:f.get('end_time'),slot_minutes:Number(f.get('slot_minutes')),mode:f.get('mode'),is_active:true}});notify('Availability saved');render()}catch(x){notify(x.message,'error')}});
 click('.delete-availability',async e=>{try{await api(`/api/doctor/availability/${e.currentTarget.dataset.id}`,{method:'DELETE'});render()}catch(x){notify(x.message,'error')}});
 click('.accept-appt,.reject-appt',async e=>{const b=e.currentTarget;try{await api(`/api/doctor/appointments/${b.dataset.id}/respond`,{method:'PUT',body:{status:b.classList.contains('accept-appt')?'accepted':'rejected'}});notify('Appointment updated');render()}catch(x){notify(x.message,'error')}});
 click('.cancel-appt',async e=>{if(!confirm('Cancel this appointment?'))return;try{await api(`/api/appointments/${e.currentTarget.dataset.id}/cancel`,{method:'PUT',body:{reason:'Cancelled by patient'}});notify('Appointment cancelled');render()}catch(x){notify(x.message,'error')}});
 click('.approve-doctor',async e=>{const b=e.currentTarget;try{await api(`/api/admin/doctors/${b.dataset.id}/verify`,{method:'PUT',body:{approve:b.dataset.approve==='true'}});notify('Doctor status updated');render()}catch(x){notify(x.message,'error')}});
 click('.toggle-user',async e=>{const b=e.currentTarget;try{await api(`/api/admin/users/${b.dataset.id}/active`,{method:'PUT',body:{is_active:b.dataset.active==='true'}});render()}catch(x){notify(x.message,'error')}});
 click('.review-alert',async e=>{try{await api(`/api/doctor/alerts/${e.currentTarget.dataset.id}/review?status=needs_followup`,{method:'POST'});notify('Alert reviewed');render()}catch(x){notify(x.message,'error')}});
 on('#danger-form',async e=>{e.preventDefault();const f=new FormData(e.target);const body={symptom_codes:f.getAll('symptom_codes'),description:f.get('description')||'',systolic:f.get('systolic')?Number(f.get('systolic')):null,diastolic:f.get('diastolic')?Number(f.get('diastolic')):null,temperature_c:f.get('temperature_c')?Number(f.get('temperature_c')):null,language:f.get('language')};try{const r=await api('/api/ai/danger-check',{method:'POST',body});alert(`${r.level.toUpperCase()}

${r.guidance}

${r.emergency_notice||''}`);render()}catch(x){notify(x.message,'error')}});
 on('#reminder-form',async e=>{e.preventDefault();const f=new FormData(e.target);try{await api('/api/patient/reminders',{method:'POST',body:{kind:'general',message:f.get('message'),remind_at:new Date(f.get('remind_at')).toISOString()}});notify('Reminder added')}catch(x){notify(x.message,'error')}});
}
bindShell();
if(state.token&&state.user)render();else renderAuth();
