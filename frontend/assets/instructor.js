import { SERVICES, api, decodeToken, q } from "./app.js";

async function loadInstructorDashboard(){
  const me = decodeToken();
  q("#instructorName").value = me.name || me.email;

  // list courses for this instructor
  const courses = await api(`${SERVICES.catalog}/courses?instructor_email=${encodeURIComponent(me.email)}`);
  const sel = q("#courseSelect");
  sel.innerHTML = `<option value="">Select</option>` + courses.map(c=>`<option value="${c.id}">${c.id} - ${c.name}</option>`).join("");

  async function loadRoster(){
    const cid = sel.value;
    if(!cid) return;
    const roster = await api(`${SERVICES.enroll}/roster?course_id=${encodeURIComponent(cid)}`);
    const tbody = q("#rosterRows"); tbody.innerHTML="";
    roster.forEach((r,i)=>{
      tbody.innerHTML += `<tr><td>${String(i+1).padStart(2,"0")}. ${r.student_id}</td><td>${r.student_name}</td><td>${r.email}</td><td>${r.marks ?? "-"}</td></tr>`;
    });
  }
  sel.onchange = loadRoster;

  q("#uploadBtn").onclick = async ()=>{
    const file = q("#csvFile").files[0];
    if(!file || !sel.value) return alert("Pick a course and a CSV file.");
    const fd = new FormData(); fd.append("file", file);
    await fetch(`${SERVICES.enroll}/grades/upload?course_id=${encodeURIComponent(sel.value)}`, {method:"POST", body: fd});
    await loadRoster();
    alert("Uploaded marks");
  };

  q("#requestBtn").onclick = async ()=>{
    q("#reqPopup").style.display="block";
  };
  q("#reqCancel").onclick = ()=> q("#reqPopup").style.display="none";
  q("#reqSend").onclick = async ()=>{
    await api(`${SERVICES.notify}/requests`, {method:"POST", body: JSON.stringify({
      instructor_email: me.email,
      description_text: q("#reqDesc").value,
      prereq_text: q("#reqPrereq").value,
      capacity_change: parseInt(q("#reqCap").value || "0")
    })});
    q("#reqPopup").style.display="none";
    alert("Request sent to Admin");
  };

  q("#prevReqBtn").onclick = async ()=>{
    const items = await api(`${SERVICES.notify}/instructor/requests?email=${encodeURIComponent(me.email)}`);
    const cont = q("#prevList"); cont.innerHTML = "";
    items.forEach(it=>{
      cont.innerHTML += `<div class="card">
        <div><b>Update Course Description</b><div class="box">${it.description_text || ""}</div></div>
        <div><b>Add/Edit Prerequisites</b><div class="box">${it.prereq_text || ""}</div></div>
        <div><b>Change Course Capacity to: </b>${it.capacity_change ?? "-"}</div>
      </div>`;
    });
    q("#prevPopup").style.display="block";
  };
  q("#prevBack").onclick = ()=> q("#prevPopup").style.display="none";
}

export { loadInstructorDashboard };
