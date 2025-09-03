import { SERVICES, api, q } from "./app.js";

async function loadAdminDashboard(){
  // Notifications popup
  q("#notifBtn").onclick = async ()=>{
    const items = await api(`${SERVICES.notify}/admin/requests`);
    const container = q("#notifList"); container.innerHTML="";
    items.forEach(it=>{
      container.innerHTML += `<div class="card">
        <div class="badge">${it.instructor_email}</div>
        <div><b>Update Course Description</b><div class="box">${it.description_text || ""}</div></div>
        <div><b>Add/Edit Prerequisites</b><div class="box">${it.prereq_text || ""}</div></div>
        <div><b>Change Course Capacity to: </b>${it.capacity_change ?? "-"}</div>
      </div>`;
    });
    q("#notifPopup").style.display="block";
  };
  q("#notifBack").onclick = ()=> q("#notifPopup").style.display="none";

  // Manage Students
  async function renderStudents(){
    const by = q("#sBy").value; const term = q("#sQ").value.trim();
    const rows = await api(`${SERVICES.student}/students?by=${encodeURIComponent(by)}&q=${encodeURIComponent(term)}`);
    const tbody = q("#stuRows"); tbody.innerHTML="";
    rows.forEach((s,i)=>{
      const tr = document.createElement("tr");
      tr.innerHTML = `<td>${s.student_ident}</td><td>${s.name}</td><td>${s.email}</td><td>${s.department_id}</td>`;
      tr.onclick = ()=> openEditStudent(s);
      tbody.appendChild(tr);
    });
  }
  q("#sQ").oninput = renderStudents; q("#sBy").onchange = renderStudents; q("#sViewAll").onclick = renderStudents;
  await renderStudents();

  // Add Student popup
  q("#sAdd").onclick = async ()=>{
    const deps = await api(`${SERVICES.dept}/departments`);
    const quals = await api(`${SERVICES.catalog}/qualifications`);
    q("#addStuDeps").innerHTML = deps.map(d=>`<option value="${d.id}">${d.name}</option>`).join("");
    q("#addStuQuals").innerHTML = quals.map(qo=>`<label><input type="checkbox" value="${qo.name}"> ${qo.name}</label>`).join("");
    // load published courses by department when selected
    q("#addStuDeps").onchange = async ()=>{
      const list = await api(`${SERVICES.catalog}/courses?department_id=${q("#addStuDeps").value}&published=1`);
      const cont = q("#addStuCourses"); cont.innerHTML="";
      let added=0;
      list.forEach(c=>{
        const item = document.createElement("div"); item.className="selectable";
        item.innerHTML = `<span>${c.id} - ${c.name} (${c.total_capacity - c.available_seats}/${c.total_capacity})</span>`;
        item.onclick = ()=> {
          if(item.classList.contains("sel")){ item.classList.remove("sel"); added--; }
          else{ if(added>=7){return;} item.classList.add("sel"); added++; }
          q("#addedCounter").textContent = `${added}/7`;
        };
        cont.appendChild(item);
      });
    };
    q("#addStuDeps").dispatchEvent(new Event("change"));
    q("#addStuPopup").style.display="block";
  };
  q("#addStuBack").onclick = ()=> q("#addStuPopup").style.display="none";
  q("#addStuSubmit").onclick = async ()=>{
    const email = q("#addStuEmail").value.trim();
    const dep = parseInt(q("#addStuDeps").value);
    const quals = [...q("#addStuQuals").querySelectorAll("input:checked")].map(x=>x.value);
    // create user credential if not already present (optional)
    // create student profile
    const res = await api(`${SERVICES.student}/students`, {method:"POST", body: JSON.stringify({
      user_id: Math.floor(Math.random()*1000000)+100,   // if Auth not created yet; acts as unique reference
      name: email.split("@")[0],
      email: email, department_id: dep, qualifications: quals
    })});
    // enroll selected courses subject to validations
    const added = [...q("#addStuCourses").querySelectorAll(".selectable.sel")].map(x=>x.textContent.trim().split(" ")[0]);
    for(const cid of added){
      try{ await api(`${SERVICES.enroll}/enroll`, {method:"POST", body: JSON.stringify({student_user_id: res.student_id, course_id: cid})}); }catch(e){}
    }
    q("#addStuPopup").style.display="none";
    alert("Student added");
    await renderStudents();
  };

  // Edit Student popup
  async function openEditStudent(s){
    q("#editStuPopup").style.display="block";
    q("#editStuId").value = s.student_ident;
    q("#editStuEmail").value = s.email;
    q("#editStuDept").value = s.department_id;

    // load courses for department
    const list = await api(`${SERVICES.catalog}/courses?department_id=${s.department_id}&published=1`);
    const cont = q("#editStuCourses"); cont.innerHTML=""; let added=0;
    const sem = await api(`${SERVICES.enroll}/semester/current`);
    const my = await api(`${SERVICES.enroll}/enrollments/student/${s.user_id}?semester=${sem.number}`);
    list.forEach(c=>{
      const item = document.createElement("div"); item.className="selectable";
      const isOn = my.find(e=>e.course_id===c.id);
      if(isOn){ item.classList.add("sel"); added++; }
      item.innerHTML = `<span>${c.id} - ${c.name} (${c.total_capacity - c.available_seats}/${c.total_capacity})</span>`;
      item.onclick = async ()=>{
        if(item.classList.contains("sel")){
          await api(`${SERVICES.enroll}/cancel`, {method:"POST", body: JSON.stringify({student_user_id:s.user_id, course_id:c.id})});
          item.classList.remove("sel"); added--;
        }else{
          if(added>=7) return;
          try{ await api(`${SERVICES.enroll}/enroll`, {method:"POST", body: JSON.stringify({student_user_id:s.user_id, course_id:c.id})}); item.classList.add("sel"); added++; }catch(e){ alert("Validation failed"); }
        }
        q("#editAddedCounter").textContent = `${added}/7`;
      };
      cont.appendChild(item);
    });
    q("#editAddedCounter").textContent = `${added}/7`;
  }
  q("#editStuBack").onclick = ()=> q("#editStuPopup").style.display="none";

  // Manage Instructors
  async function renderInstructors(){
    const by = q("#iBy").value; const term = q("#iQ").value.trim();
    const rows = await api(`${SERVICES.instructor}/instructors?by=${encodeURIComponent(by)}&q=${encodeURIComponent(term)}`);
    const tbody = q("#insRows"); tbody.innerHTML="";
    rows.forEach(r=>{
      const tr = document.createElement("tr");
      tr.innerHTML = `<td>${r.id}</td><td>${r.name}</td><td>${r.email}</td>`;
      tr.onclick = ()=> openEditInstructor(r);
      tbody.appendChild(tr);
    });
  }
  q("#iQ").oninput = renderInstructors; q("#iBy").onchange = renderInstructors; q("#iViewAll").onclick = renderInstructors;
  await renderInstructors();

  q("#iAdd").onclick = ()=> q("#addInsPopup").style.display="block";
  q("#addInsBack").onclick = ()=> q("#addInsPopup").style.display="none";
  q("#addInsSubmit").onclick = async ()=>{
    await api(`${SERVICES.instructor}/instructors`, {method:"POST", body: JSON.stringify({
      name: q("#addInsName").value.trim() || q("#addInsEmail").value.split("@")[0],
      email: q("#addInsEmail").value.trim()
    })});
    q("#addInsPopup").style.display="none"; await renderInstructors();
  };

  async function openEditInstructor(r){
    q("#editInsPopup").style.display="block";
    q("#editInsId").value = r.id;
    q("#editInsEmail").value = r.email;
    // show read-only courses taught (from Catalog)
    const list = await api(`${SERVICES.catalog}/courses?instructor_email=${encodeURIComponent(r.email)}`);
    const tbody = q("#insCourseRows"); tbody.innerHTML="";
    list.forEach((c,i)=>{
      tbody.innerHTML += `<tr><td>${String(i+1).padStart(2,"0")}. ${c.id}</td><td>${c.name}</td><td>${c.total_capacity - c.available_seats}/${c.total_capacity}</td><td>${c.schedule.map(s=>`${s.day} ${s.start}`).join("<br>")}</td><td>${c.schedule[0]?.location||"-"}</td></tr>`;
    });
  }
  q("#editInsBack").onclick = ()=> q("#editInsPopup").style.display="none";

  // Manage Courses
  async function renderCourses(){
    const by = q("#cBy").value; const term = q("#cQ").value.trim();
    const rows = await api(`${SERVICES.catalog}/courses?q=${encodeURIComponent(term)}`);
    const tbody = q("#courseRows"); tbody.innerHTML="";
    rows.forEach(r=>{
      const tr = document.createElement("tr");
      tr.innerHTML = `<td>${r.id}</td><td>${r.name}</td><td>${r.instructor_email||"-"}</td><td>${r.total_capacity}</td><td>${r.available_seats}</td><td>${r.is_published? "Yes":"No"}</td>`;
      tr.onclick = ()=> openEditCourse(r);
      tbody.appendChild(tr);
    });
  }
  q("#cQ").oninput = renderCourses; q("#cBy").onchange = renderCourses; q("#cViewAll").onclick = renderCourses;
  await renderCourses();

  q("#cAdd").onclick = ()=> openCourseAdd();
  function openCourseAdd(){
    q("#courseFormTitle").textContent = "Add Course";
    q("#cfId").value=""; q("#cfName").value=""; q("#cfDept").value="1";
    q("#cfDesc").value=""; q("#cfInstr").value=""; q("#cfCap").value="50"; q("#cfAvail").value="50";
    q("#cfSched").value='[{"day":"Mon","start":"10:30","end":"12:30","location":"Hall A"}]';
    q("#cfPrereq").value='["Ordinary Level Exam"]';
    q("#courseEditPopup").dataset.mode="add";
    q("#courseEditPopup").style.display="block";
  }
  function openEditCourse(r){
    q("#courseFormTitle").textContent = r.name;
    q("#cfId").value=r.id; q("#cfName").value=r.name; q("#cfDept").value=r.department_id;
    q("#cfDesc").value=r.description; q("#cfInstr").value=r.instructor_email||"";
    q("#cfCap").value=r.total_capacity; q("#cfAvail").value=r.available_seats;
    q("#cfSched").value=JSON.stringify(r.schedule);
    q("#cfPrereq").value=JSON.stringify(r.prerequisites);
    q("#courseEditPopup").dataset.mode="edit";
    q("#courseEditPopup").style.display="block";
  }
  q("#courseBack").onclick = ()=> q("#courseEditPopup").style.display="none";
  q("#courseSave").onclick = async ()=>{
    const payload = {
      id: q("#cfId").value.trim(),
      name: q("#cfName").value.trim(),
      description: q("#cfDesc").value.trim(),
      department_id: parseInt(q("#cfDept").value),
      instructor_email: q("#cfInstr").value.trim(),
      total_capacity: parseInt(q("#cfCap").value),
      available_seats: parseInt(q("#cfAvail").value),
      schedule: JSON.parse(q("#cfSched").value),
      prerequisites: JSON.parse(q("#cfPrereq").value),
      is_published: 1
    };
    if(q("#courseEditPopup").dataset.mode==="add"){
      await api(`${SERVICES.catalog}/courses`, {method:"POST", body: JSON.stringify(payload)});
    }else{
      await api(`${SERVICES.catalog}/courses/${encodeURIComponent(payload.id)}`, {method:"PUT", body: JSON.stringify(payload)});
    }
    q("#courseEditPopup").style.display="none"; await renderCourses();
  };

  // Reports
  q("#repRun").onclick = async ()=>{
    const dept = parseInt(q("#repDept").value || "1");
    const rows = await api(`${SERVICES.reports}/reports/capacity?department_id=${dept}&threshold=${parseFloat(q("#repThresh").value||"0.9")}`);
    const tbody = q("#repRows"); tbody.innerHTML="";
    rows.forEach(r=>{
      tbody.innerHTML += `<tr><td>${r.course_id}</td><td>${r.course_name}</td><td>${r.enrolled}/${r.capacity}</td><td>${r.utilization}%</td></tr>`;
    });
  };
}

export { loadAdminDashboard };
