import { SERVICES, api, decodeToken, q, qa } from "./app.js";

async function loadEnrollPage(){
  const me = decodeToken();
  const sem = await api(`${SERVICES.enroll}/semester/current`);
  q("#semesterLabel").textContent = `You Have to Enroll to The ${sem.number} Semester`;

  // fetch student profile
  const student = await api(`${SERVICES.student}/students/by-user/${parseInt(me.sub)}`);
  q("#addedCount").textContent = "0/7";

  // list published courses for student's department
  const courses = await api(`${SERVICES.catalog}/courses?department_id=${student.department_id}&published=1`);
  const myEnrolls = await api(`${SERVICES.enroll}/enrollments/student/${parseInt(me.sub)}?semester=${sem.number}`);

  const tbody = q("#courseRows");
  tbody.innerHTML = "";
  let count = 0;
  courses.forEach((c, idx) => {
    const enrolled = myEnrolls.find(e => e.course_id === c.id);
    if(enrolled) count++;
    const tr = document.createElement("tr");
    tr.className = enrolled ? "enrolled" : "";
    tr.innerHTML = `
      <td>${String(idx+1).padStart(2,"0")}. ${c.id}</td>
      <td>${c.name}</td>
      <td>${c.instructor_email || "-"}</td>
      <td>${c.schedule.map(s=>`${s.day} ${s.start}`).join("<br>")}</td>
      <td>${c.schedule[0]?.location || "-"}</td>
      <td>${c.total_capacity - c.available_seats}/${c.total_capacity}</td>
      <td><input type="checkbox" ${enrolled ? "checked":""} disabled></td>
    `;
    tr.addEventListener("click", ()=> {
      window.location.href = `./course_details.html?course=${encodeURIComponent(c.id)}`;
    });
    tbody.appendChild(tr);
  });
  q("#addedCount").textContent = `${count}/7`;

  q("#startBtn").onclick = async () => {
    await api(`${SERVICES.enroll}/finalize`, {method:"POST", body: JSON.stringify({student_user_id: parseInt(me.sub)})});
    window.location.href = "./student_dashboard.html";
  };
}

async function loadCourseDetails(){
  const me = decodeToken();
  const url = new URL(window.location.href);
  const courseId = url.searchParams.get("course");
  const course = await api(`${SERVICES.catalog}/courses/${courseId}`);
  const sem = await api(`${SERVICES.enroll}/semester/current`);
  const myEnrolls = await api(`${SERVICES.enroll}/enrollments/student/${parseInt(me.sub)}?semester=${sem.number}`);
  const enrolled = myEnrolls.find(e => e.course_id === course.id);

  q("#cname").textContent = course.name;
  q("#cdesc").textContent = course.description;
  q("#cinstructor").value = course.instructor_email || "";
  q("#cavail").value = course.available_seats;
  q("#ccap").value = course.total_capacity;
  q("#cschedule").value = course.schedule.map(s=>`${s.day} ${s.start} to ${s.end}`).join("    ");
  const pre = q("#cprereq"); pre.innerHTML = "";
  course.prerequisites.forEach(p=>{
    const chip = document.createElement("span"); chip.className="chip"; chip.textContent=p; pre.appendChild(chip);
  });

  const btn = q("#actionBtn");
  const full = course.available_seats <= 0;

  const isFinalized = (await api(`${SERVICES.enroll}/finalized/${parseInt(me.sub)}?semester=${sem.number}`)).finalized;

  if(enrolled && !isFinalized){
    btn.textContent = "Cancel";
    btn.onclick = async ()=>{
      await api(`${SERVICES.enroll}/cancel`, {method:"POST", body: JSON.stringify({student_user_id: parseInt(me.sub), course_id: course.id})});
      window.location.href = "./student_enroll.html";
    };
  } else if(full){
    q("#fullMsg").style.display="block";
    btn.textContent = "Add to the Waiting List";
    btn.onclick = async ()=>{
      await api(`${SERVICES.enroll}/waitlist`, {method:"POST", body: JSON.stringify({student_user_id: parseInt(me.sub), course_id: course.id})});
      window.location.href = "./student_enroll.html";
    };
  } else {
    btn.textContent = "Enroll";
    btn.onclick = async ()=>{
      await api(`${SERVICES.enroll}/enroll`, {method:"POST", body: JSON.stringify({student_user_id: parseInt(me.sub), course_id: course.id})});
      window.location.href = "./student_enroll.html";
    };
  }

  q("#backBtn").onclick = ()=> window.location.href="./student_enroll.html";
}

async function loadStudentDashboard(){
  const me = decodeToken();
  const sem = await api(`${SERVICES.enroll}/semester/current`);
  q("#semTitle").textContent = `Semester - ${sem.number}`;
  const enrolls = await api(`${SERVICES.enroll}/enrollments/student/${parseInt(me.sub)}?semester=${sem.number}`);
  const tbody = q("#schedRows"); tbody.innerHTML="";
  const calList = [];
  for(let i=0;i<enrolls.length;i++){
    const c = await api(`${SERVICES.catalog}/courses/${enrolls[i].course_id}`);
    const loc = c.schedule[0]?.location || "-";
    tbody.innerHTML += `
      <tr>
        <td>${String(i+1).padStart(2,"0")}. ${c.id}</td>
        <td>${c.name}</td>
        <td>${c.instructor_email || "-"}</td>
        <td>${c.schedule.map(s=>`${s.day} ${s.start}<br>${s.day==='Fri'?'Fri':''} ${s.end}`).join("")}</td>
        <td>${loc}</td>
      </tr>`;
    c.schedule.forEach(s => calList.push({day:s.day, label:`${c.name} (${s.day} ${s.start})`}));
  }
  // simple calendar render (current month labels only)
  const days = ["Mon","Tue","Wed","Thu","Fri","Sat","Sun"];
  const cal = q("#calendarDays"); cal.innerHTML = "";
  days.forEach(d=>{
    const li = document.createElement("button");
    li.textContent = d; li.className="daybtn";
    li.onclick = ()=>{
      const onDay = calList.filter(x=>x.day===d).map(x=>x.label);
      q("#calResult").textContent = onDay.length? onDay.join(" | ") : "No classes";
    };
    cal.appendChild(li);
  });

  // Past results
  const past = await api(`${SERVICES.enroll}/grades/past/${parseInt(me.sub)}`);
  const pr = q("#pastResults"); pr.innerHTML="";
  past.forEach(p=>{
    pr.innerHTML += `<div class="row"><div>${p.semester_number}</div><div>${p.course_name}</div><div>${p.grade}</div></div>`;
  });
}

export { loadEnrollPage, loadCourseDetails, loadStudentDashboard };
