// Global config for service base URLs
const SERVICES = {
  auth:       "http://127.0.0.1:8001",
  dept:       "http://127.0.0.1:8002",
  catalog:    "http://127.0.0.1:8003",
  student:    "http://127.0.0.1:8004",
  instructor: "http://127.0.0.1:8005",
  enroll:     "http://127.0.0.1:8006",
  notify:     "http://127.0.0.1:8007",
  reports:    "http://127.0.0.1:8008",
};

function saveToken(t) { localStorage.setItem("ne_token", t); }
function getToken() { return localStorage.getItem("ne_token") || ""; }
function clearToken(){ localStorage.removeItem("ne_token"); }
function decodeToken(){
  const t = getToken();
  if(!t) return null;
  try{
    const payload = t.split(".")[1];
    return JSON.parse(atob(payload));
  }catch(e){ return null; }
}

async function api(url, options={}){
  const headers = options.headers || {};
  if(!headers["Content-Type"] && !(options.body instanceof FormData)){
    headers["Content-Type"] = "application/json";
  }
  const token = getToken();
  if(token){ headers["Authorization"] = "Bearer " + token; }
  const res = await fetch(url, {...options, headers});
  if(!res.ok){
    const msg = await res.text();
    throw new Error(msg || ("HTTP "+res.status));
  }
  const ct = res.headers.get("content-type") || "";
  return ct.includes("application/json") ? res.json() : res.text();
}

function ensureRole(expected){
  const d = decodeToken();
  if(!d || d.role !== expected){
    window.location.href = "./login.html";
  }
}

function q(sel){ return document.querySelector(sel); }
function qa(sel){ return [...document.querySelectorAll(sel)]; }

export { SERVICES, api, saveToken, getToken, clearToken, decodeToken, ensureRole, q, qa };
