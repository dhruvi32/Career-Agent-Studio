// Career Agent Studio Controller — Public Self-Contained Copilot & Onboarding UI
document.addEventListener("DOMContentLoaded", () => {
  const state = {
    jobs: [],
    applications: [],
    stats: {},
    settings: {},
    profile: {},
    onboardingComplete: true,
    companies: [],
    totalDiscovered: 0,
    activeTab: "newJobs",
    trackerView: "kanban",
    visibleJobsLimit: 24,
    filters: {
      search: "",
      location: "",
      companies: [],
      minScore: 60,
      maxAgeDays: 0,
      sort: "newest"
    },
    extractedExperience: [],
    rawResumeText: "",
    lastParsedFileText: "",
    uploadedFile: null,
    pendingApplyJobId: null,
    editingAppJobId: null
  };

  function parseNumOr(val, fallback) {
    const trimmed = String(val == null ? "" : val).trim();
    if (trimmed === "") return fallback;
    const n = parseFloat(trimmed);
    return Number.isFinite(n) ? n : fallback;
  }

  function parseIntOr(val, fallback) {
    const trimmed = String(val == null ? "" : val).trim();
    if (trimmed === "") return fallback;
    const n = parseInt(trimmed, 10);
    return Number.isFinite(n) ? n : fallback;
  }

  function escapeHtml(str) {
    return String(str == null ? "" : str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function safeUrl(url) {
    const val = String(url || "").trim();
    if (/^https?:\/\//i.test(val) || val.startsWith("/")) return val;
    return "#";
  }

  // DOM Elements
  const btnScanJobs = document.getElementById("btnScanJobs");
  const scanSpinner = document.getElementById("scanSpinner");
  const scanBtnText = document.getElementById("scanBtnText");

  const btnThemeToggle = document.getElementById("btnThemeToggle");
  const themeIcon = document.getElementById("themeIcon");
  const themeLabel = document.getElementById("themeLabel");

  const tabNewJobs = document.getElementById("tabNewJobs");
  const tabTracker = document.getElementById("tabTracker");
  const badgeNewJobs = document.getElementById("badgeNewJobs");
  const badgeTracker = document.getElementById("badgeTracker");
  const viewNewJobs = document.getElementById("viewNewJobs");
  const viewTracker = document.getElementById("viewTracker");
  const trackerViewControls = document.getElementById("trackerViewControls");
  const btnViewKanban = document.getElementById("btnViewKanban");
  const btnViewTable = document.getElementById("btnViewTable");
  const kanbanContainer = document.getElementById("kanbanContainer");
  const tableContainer = document.getElementById("tableContainer");

  const searchInput = document.getElementById("searchInput");
  const companyFilterWrap = document.getElementById("companyFilterWrap");
  const companyFilterBtn = document.getElementById("companyFilterBtn");
  const companyFilterLabel = document.getElementById("companyFilterLabel");
  const companyFilterMenu = document.getElementById("companyFilterMenu");
  const companyFilterSearch = document.getElementById("companyFilterSearch");
  const btnClearCompanies = document.getElementById("btnClearCompanies");
  const companyFilterList = document.getElementById("companyFilterList");
  const ageFilter = document.getElementById("ageFilter");
  const sortFilter = document.getElementById("sortFilter");
  const scoreFilter = document.getElementById("scoreFilter");
  const scoreFilterVal = document.getElementById("scoreFilterVal");
  const jobsGrid = document.getElementById("jobsGrid");
  const jobsEmptyState = document.getElementById("jobsEmptyState");
  const jobsEmptyTitle = document.getElementById("jobsEmptyTitle");
  const jobsEmptyMsg = document.getElementById("jobsEmptyMsg");
  const jobsEmptyActions = document.getElementById("jobsEmptyActions");

  // Drawer Elements
  const assetModal = document.getElementById("assetModal");
  const btnCloseDrawer = document.getElementById("btnCloseDrawer");
  const drawerTabAts = document.getElementById("drawerTabAts");
  const drawerTabCheat = document.getElementById("drawerTabCheat");
  const drawerTabAlumni = document.getElementById("drawerTabAlumni");
  const drawerTabResume = document.getElementById("drawerTabResume");
  const drawerContentAts = document.getElementById("drawerContentAts");
  const drawerContentCheat = document.getElementById("drawerContentCheat");
  const drawerContentAlumni = document.getElementById("drawerContentAlumni");
  const drawerContentResume = document.getElementById("drawerContentResume");

  // Modals
  const modalOnboarding = document.getElementById("modalOnboarding");
  const btnCloseOnboarding = document.getElementById("btnCloseOnboarding");
  const obStep1 = document.getElementById("onboardStep1");
  const obStep2 = document.getElementById("onboardStep2");
  const obStep3 = document.getElementById("onboardStep3");
  const obDropzone = document.getElementById("onboardDropzone");
  const obFileInput = document.getElementById("onboardFileInput");
  const obFileNameBadge = document.getElementById("onboardFileStatus");
  const obResumeText = document.getElementById("onboardResumeText");
  const obParseFeedback = document.getElementById("onboardParseWarning");
  const onboardExtractBanner = document.getElementById("onboardExtractBanner");

  const modalProfile = document.getElementById("modalProfile");
  const btnOpenProfile = document.getElementById("btnOpenProfile");
  const btnCloseProfile = document.getElementById("btnCloseProfile");
  const btnCancelProfile = document.getElementById("btnCancelProfile");
  const btnSaveProfile = document.getElementById("btnSaveProfile");
  const profResumeFile = document.getElementById("profFileInput");
  const btnProfUpload = document.getElementById("btnProfUpload");

  const modalApplyConfirm = document.getElementById("modalApplyConfirm");
  const modalApplyJobInfo = document.getElementById("modalApplyJobInfo");
  const modalApplyNote = document.getElementById("modalApplyNote");
  const btnCancelApplyModal = document.getElementById("btnCancelApplyModal");
  const btnCancelApplyConfirm = document.getElementById("btnCancelApplyConfirm");
  const btnConfirmApply = document.getElementById("btnConfirmApply");

  const modalEditApp = document.getElementById("modalEditApp");
  const btnCloseEditApp = document.getElementById("btnCloseEditApp");
  const btnCancelEditApp = document.getElementById("btnCancelEditApp");
  const btnSaveEditApp = document.getElementById("btnSaveEditApp");

  const modalSettings = document.getElementById("modalSettings");
  const btnOpenSettings = document.getElementById("btnOpenSettings");
  const btnCloseSettings = document.getElementById("btnCloseSettings");
  const btnCancelSettings = document.getElementById("btnCancelSettings");
  const btnSaveSettings = document.getElementById("btnSaveSettings");

  // ==========================================
  // Theme Switcher (Default Daylight / Night)
  // ==========================================
  function syncThemeUI() {
    const isNight = document.documentElement.classList.contains("theme-night");
    themeIcon.innerText = isNight ? "☀️" : "🌙";
    themeLabel.innerText = isNight ? "Default" : "Night";
  }

  btnThemeToggle.addEventListener("click", () => {
    const isNight = document.documentElement.classList.toggle("theme-night");
    localStorage.setItem("career_agent_theme", isNight ? "night" : "default");
    syncThemeUI();
    showToast(isNight ? "Switched to Obsidian Night Mode" : "Switched to Default Daylight Mode", "info");
  });
  syncThemeUI();

  function updateHeroGreeting(candidateName = "") {
    const hr = new Date().getHours();
    const greet = hr < 12 ? "Good Morning" : (hr < 17 ? "Good Afternoon" : "Good Evening");
    const cleanName = candidateName && candidateName !== "Your Full Name" ? candidateName.split(" ")[0] : "";
    const who = cleanName ? `, ${cleanName}` : "";
    const el = document.getElementById("heroGreeting");
    if (el) el.innerText = `${greet}${who} — Your Personalized Career Pipeline is Live`;
  }

  function renderDynamicLocationChips(locations = []) {
    const wrap = document.getElementById("locationFilterChips");
    const heroWrap = document.getElementById("heroQuickPresets");
    const cleaned = [];
    const seen = new Set();
    (locations || []).forEach(loc => {
      const l = String(loc || "").trim();
      if (!l) return;
      const lower = l.toLowerCase();
      if (lower.includes("worldwide") || lower === "global" || lower === "anywhere") return;
      if (!seen.has(lower)) {
        seen.add(lower);
        cleaned.push(l);
      }
    });
    if (!seen.has("remote")) cleaned.unshift("Remote");
    const topLocs = cleaned.slice(0, 4);

    if (wrap) {
      let html = `<button class="loc-chip ${state.filters.location === "" ? "active" : ""} px-3.5 py-1.5 rounded-full text-xs font-semibold" data-loc="">All Locations</button>`;
      topLocs.forEach(loc => {
        const active = state.filters.location === loc ? "active" : "";
        html += `<button class="loc-chip ${active} px-3.5 py-1.5 rounded-full text-xs font-semibold" data-loc="${escapeHtml(loc)}">${escapeHtml(loc)}</button>`;
      });
      wrap.innerHTML = html;
      wrap.querySelectorAll(".loc-chip").forEach(chip => {
        chip.addEventListener("click", () => {
          wrap.querySelectorAll(".loc-chip").forEach(c => c.classList.remove("active"));
          chip.classList.add("active");
          state.filters.location = chip.dataset.loc;
          fetchJobs(true);
        });
      });
    }

    if (heroWrap) {
      let hHtml = `<button class="hero-chip px-3.5 py-1.5 rounded-full text-xs font-bold" onclick="applyQuickPreset('top90')">🔥 Top 90%+ Picks</button>`;
      topLocs.slice(0, 2).forEach(loc => {
        const icon = loc.toLowerCase().includes("remote") ? "🌍" : "📍";
        hHtml += `<button class="hero-chip px-3.5 py-1.5 rounded-full text-xs font-bold" data-quick-loc="${escapeHtml(loc)}">${icon} ${escapeHtml(loc)}</button>`;
      });
      hHtml += `<button class="hero-chip px-3.5 py-1.5 rounded-full text-xs font-bold" onclick="applyQuickPreset('reset')">✨ Show All</button>`;
      heroWrap.innerHTML = hHtml;
      heroWrap.querySelectorAll("[data-quick-loc]").forEach(btn => {
        btn.addEventListener("click", () => {
          applyLocationQuickPreset(btn.dataset.quickLoc);
        });
      });
    }
  }

  function applySettingsToUI(s) {
    state.settings = s || {};
    if (s.candidate_name) updateHeroGreeting(s.candidate_name);
    const thresh = parseInt(s.match_score_threshold ?? 60, 10);
    if (!Number.isNaN(thresh)) {
      const labelEl = document.getElementById("kpiMatchesLabel");
      if (labelEl) labelEl.innerText = `Matches (≥${thresh}%)`;
    }
    if (Array.isArray(s.locations)) {
      renderDynamicLocationChips(s.locations);
    }
    const hintSkills = (s.skills || []).slice(0, 2);
    const hintComp = (s.target_companies || [])[0];
    const hints = [...hintSkills, hintComp].filter(Boolean);
    if (hints.length && searchInput) {
      searchInput.placeholder = `Search role, company, or skill (e.g. ${hints.join(", ")})...`;
    }
    const sub = document.getElementById("heroSubtitle");
    if (sub && s.target_roles && s.target_roles.length) {
      const rolesPreview = s.target_roles.slice(0, 3).join(", ");
      const locsPreview = (s.locations || []).slice(0, 2).join(", ");
      const parts = [`Tailored for ${rolesPreview}`];
      if (locsPreview) parts.push(locsPreview);
      if (s.expected_salary && s.expected_salary !== "Competitive") {
        parts.push(`Target: ${s.expected_salary}${s.salary_currency ? " " + s.salary_currency : ""}`);
      }
      if (s.min_experience_years != null && s.max_experience_years != null) {
        parts.push(`${s.min_experience_years}–${s.max_experience_years} yrs exp`);
      }
      sub.innerText = parts.join(" • ");
    }
  }

  // ==========================================
  // Onboarding Wizard Helpers
  // ==========================================
  function setOnboardingStep(stepNum) {
    [obStep1, obStep2, obStep3].forEach((el, idx) => {
      if (el) el.classList.toggle("hidden", idx + 1 !== stepNum);
    });
    [1, 2, 3].forEach(n => {
      const badge = document.getElementById(`stepPill${n}`);
      if (!badge) return;
      badge.classList.remove("active", "done");
      if (n === stepNum) {
        badge.classList.add("active");
      } else if (n < stepNum) {
        badge.classList.add("done");
      }
    });
  }

  function showParseFeedback(msg, isWarning = false) {
    if (!obParseFeedback) return;
    obParseFeedback.className = isWarning
      ? "p-3 rounded-xl bg-amber-500/15 border border-amber-500/30 text-amber-600 font-semibold"
      : "p-3 rounded-xl bg-emerald-500/15 border border-emerald-500/30 text-emerald-600 font-semibold";
    obParseFeedback.innerText = msg;
    obParseFeedback.classList.remove("hidden");
  }

  function populateStep2And3FromExtracted(ext) {
    if (!ext) return;
    document.getElementById("obName").value = ext.name || "";
    document.getElementById("obEmail").value = ext.email || "";
    document.getElementById("obPhone").value = ext.phone || "";
    document.getElementById("obLocation").value = ext.location || "";
    document.getElementById("obLinkedin").value = ext.linkedin_url || "";
    document.getElementById("obGithub").value = ext.github_url || "";
    document.getElementById("obRole").value = ext.current_role || "";
    document.getElementById("obCompany").value = ext.current_company || "";
    document.getElementById("obExpYears").value = ext.total_experience_years || "";

    const edu0 = (ext.education && ext.education[0]) || {};
    document.getElementById("obDegree").value = edu0.degree || "";
    document.getElementById("obInstitution").value = edu0.institution || "";
    document.getElementById("obEduPeriod").value = edu0.period || "";

    document.getElementById("obSkills").value = (ext.skills || []).join(", ");
    document.getElementById("obCerts").value = (ext.certifications || []).join(", ");
    document.getElementById("obHighlights").value = (ext.highlights || []).join("\n");
    state.extractedExperience = ext.experience || [];

    if (onboardExtractBanner) {
      const skCount = (ext.skills || []).length;
      const certCount = (ext.certifications || []).length;
      const expCount = (ext.experience || []).length;
      onboardExtractBanner.innerText = `✨ Auto-captured ${skCount} skills, ${expCount} experience entries, and ${certCount} certifications from your resume — review or edit anything below.`;
      onboardExtractBanner.classList.remove("hidden");
    }

    // Pre-fill Step 3 suggestions if empty
    const rolesEl = document.getElementById("obTargetRoles");
    if (rolesEl && !rolesEl.value.trim() && ext.suggested_roles && ext.suggested_roles.length) {
      rolesEl.value = ext.suggested_roles.join(", ");
    }
    const locsEl = document.getElementById("obTargetLocations");
    if (locsEl && !locsEl.value.trim()) {
      const city = (ext.location || "").split(",")[0].trim();
      locsEl.value = city && city.toLowerCase() !== "remote" ? `Remote, ${city}` : "Remote";
    }
  }

  function readFileAsBase64(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => {
        const res = String(reader.result || "");
        const b64 = res.includes(",") ? res.split(",", 2)[1] : res;
        resolve(b64);
      };
      reader.onerror = () => reject(new Error("Could not read file."));
      reader.readAsDataURL(file);
    });
  }

  async function handleResumeUploadFile(file, targetMode = "onboarding") {
    if (!file) return;
    if (targetMode === "onboarding") {
      state.uploadedFile = file;
    }
    try {
      const b64 = await readFileAsBase64(file);
      const res = await fetch("/api/resume/parse", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ filename: file.name, content_base64: b64 })
      });
      const data = await res.json();
      if (!data.success) {
        if (targetMode === "onboarding") {
          state.rawResumeText = "";
          state.lastParsedFileText = "";
          obFileNameBadge.innerText = `⚠️ Could not read: ${file.name}`;
          obFileNameBadge.classList.remove("hidden");
          showParseFeedback(data.error || "Failed to parse file.", true);
        } else {
          showToast(data.error || "Failed to parse resume", "error");
        }
        return null;
      }
      if (targetMode === "onboarding") {
        const prevAutoText = state.lastParsedFileText;
        state.rawResumeText = data.text || "";
        if (data.text) {
          obResumeText.value = data.text;
          state.lastParsedFileText = data.text.trim();
        } else {
          if (prevAutoText && obResumeText.value.trim() === prevAutoText) {
            obResumeText.value = "";
          }
          state.lastParsedFileText = "";
        }
        if (data.warnings && data.warnings.length) {
          obFileNameBadge.innerText = `⚠️ ${file.name} (needs text paste)`;
          obFileNameBadge.classList.remove("hidden");
          showParseFeedback(data.warnings.join(" "), true);
          return data;
        }
        obFileNameBadge.innerText = `✓ Loaded: ${file.name}`;
        obFileNameBadge.classList.remove("hidden");
        const ext = data.extracted || {};
        populateStep2And3FromExtracted(ext);
        showParseFeedback(
          `Extracted ${(ext.skills || []).length} skills, ${(ext.experience || []).length} roles, ${(ext.certifications || []).length} certifications.`,
          false
        );
      } else {
        if (data.warnings && data.warnings.length) {
          showToast(data.warnings[0], "error");
          return data;
        }
        state.rawResumeText = data.text || "";
        fillProfileModalFromData(data.extracted || {}, true);
        showToast(`Refreshed profile fields from ${file.name}! Review and click Save.`, "success");
      }
      return data;
    } catch (e) {
      if (targetMode === "onboarding") showParseFeedback(`Error parsing file: ${e.message}`, true);
      else showToast(`Error parsing file: ${e.message}`, "error");
      return null;
    }
  }

  if (obDropzone && obFileInput) {
    obDropzone.addEventListener("click", () => obFileInput.click());
    obDropzone.addEventListener("dragover", (e) => {
      e.preventDefault();
      obDropzone.classList.add("drag-over");
    });
    obDropzone.addEventListener("dragleave", () => obDropzone.classList.remove("drag-over"));
    obDropzone.addEventListener("drop", async (e) => {
      e.preventDefault();
      obDropzone.classList.remove("drag-over");
      const file = e.dataTransfer.files && e.dataTransfer.files[0];
      if (file) await handleResumeUploadFile(file, "onboarding");
    });
    obFileInput.addEventListener("change", async (e) => {
      const file = e.target.files && e.target.files[0];
      if (file) await handleResumeUploadFile(file, "onboarding");
    });
  }

  document.getElementById("btnSkipToManual").addEventListener("click", () => {
    if (onboardExtractBanner) onboardExtractBanner.classList.add("hidden");
    setOnboardingStep(2);
  });
  document.getElementById("btnStep2Back").addEventListener("click", () => setOnboardingStep(1));
  document.getElementById("btnStep3Back").addEventListener("click", () => setOnboardingStep(2));

  document.getElementById("btnParseAndNext").addEventListener("click", async () => {
    const pasted = obResumeText.value.trim();
    const file = state.uploadedFile || (obFileInput.files && obFileInput.files[0]);
    if (!pasted && !file) {
      showParseFeedback("Please upload a .pdf, .docx, or .txt resume or paste resume text (or click 'Fill Manually Instead').", true);
      return;
    }
    if (pasted && pasted !== state.lastParsedFileText) {
      try {
        const res = await fetch("/api/resume/parse", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text: pasted })
        });
        const data = await res.json();
        if (!data.success) {
          showParseFeedback(data.error || "Could not extract resume details.", true);
          return;
        }
        state.rawResumeText = data.text || pasted;
        state.lastParsedFileText = pasted;
        populateStep2And3FromExtracted(data.extracted || {});
      } catch (e) {
        showParseFeedback(`Resume parse error: ${e.message}`, true);
        return;
      }
    } else if (!pasted && file) {
      // File uploaded earlier produced empty text (e.g. scanned PDF)
      showParseFeedback("Could not extract text from the uploaded file. Please paste your resume text below or click 'Fill Manually Instead'.", true);
      return;
    }
    setOnboardingStep(2);
  });

  document.getElementById("btnStep2Next").addEventListener("click", () => {
    const nameVal = document.getElementById("obName").value.trim();
    if (!nameVal) {
      showToast("Please enter your full name before continuing.", "error");
      document.getElementById("obName").focus();
      return;
    }
    setOnboardingStep(3);
    syncOnboardingChips();
  });

  document.getElementById("btnFinishOnboarding").addEventListener("click", async () => {
    const splitCsv = (val) => val.split(",").map(x => x.trim()).filter(Boolean);
    const splitLines = (val) => val.split("\n").map(x => x.trim()).filter(Boolean);

    const nameVal = document.getElementById("obName").value.trim();
    const roles = splitCsv(document.getElementById("obTargetRoles").value);
    const locations = splitCsv(document.getElementById("obTargetLocations").value);

    if (!nameVal) {
      showToast("Please enter your full name.", "error");
      setOnboardingStep(2);
      return;
    }
    if (!roles.length) {
      showToast("Please enter at least one target role (e.g. Software Engineer, Data Analyst).", "error");
      document.getElementById("obTargetRoles").focus();
      return;
    }
    if (!locations.length) {
      locations.push("Remote");
    }

    const degree = document.getElementById("obDegree").value.trim();
    const inst = document.getElementById("obInstitution").value.trim();
    const eduPeriod = document.getElementById("obEduPeriod").value.trim();

    const payload = {
      profile: {
        personal: {
          name: nameVal,
          email: document.getElementById("obEmail").value.trim(),
          phone: document.getElementById("obPhone").value.trim(),
          location: document.getElementById("obLocation").value.trim(),
          linkedin_url: document.getElementById("obLinkedin").value.trim(),
          github_url: document.getElementById("obGithub").value.trim(),
          education: (degree || inst) ? [{ degree, institution: inst, period: eduPeriod, score: "" }] : []
        },
        current_role: document.getElementById("obRole").value.trim(),
        current_company: document.getElementById("obCompany").value.trim(),
        total_experience_years: parseNumOr(document.getElementById("obExpYears").value, 0),
        skills: splitCsv(document.getElementById("obSkills").value),
        certifications: splitCsv(document.getElementById("obCerts").value),
        highlights: splitLines(document.getElementById("obHighlights").value),
        experience: state.extractedExperience || [],
        raw_resume_text: state.rawResumeText || ""
      },
      criteria: {
        target_roles: roles,
        locations: locations,
        job_type: document.getElementById("obJobType")?.value || "Remote or Hybrid",
        salary_currency: document.getElementById("obCurrency").value,
        expected_salary: document.getElementById("obSalary").value.trim() || "Competitive",
        min_experience_years: parseNumOr(document.getElementById("obMinExp").value, 0),
        max_experience_years: parseNumOr(document.getElementById("obMaxExp").value, 8),
        match_score_threshold: parseIntOr(document.getElementById("obThreshold").value, 60),
        target_companies: splitCsv(document.getElementById("obTargetCompanies").value),
        work_authorization_country: document.getElementById("obWorkAuth")?.value || "",
        exclude_restricted_citizenship: document.getElementById("obExcludeRestricted") ? document.getElementById("obExcludeRestricted").checked : true
      }
    };

    const btnFinish = document.getElementById("btnFinishOnboarding");
    btnFinish.disabled = true;
    btnFinish.innerText = "Saving & Scanning Jobs...";
    try {
      const res = await fetch("/api/onboarding/complete", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });
      const data = await res.json();
      if (!data.success) {
        showToast(data.error || "Could not save profile", "error");
        return;
      }
      state.onboardingComplete = true;
      modalOnboarding.classList.add("hidden");
      if (btnCloseOnboarding) btnCloseOnboarding.classList.remove("hidden");

      const thresh = payload.criteria.match_score_threshold;
      state.filters.minScore = thresh;
      scoreFilter.value = thresh;
      scoreFilterVal.innerText = `${thresh}%`;

      await loadSettings();
      showToast("Profile saved! Scanning live jobs tailored to your preferences...", "success");
      await runLiveScan(true);
    } catch (e) {
      showToast(`Setup error: ${e.message}`, "error");
    } finally {
      btnFinish.disabled = false;
      btnFinish.innerText = "🚀 Save Profile & Scan Live Jobs";
    }
  });

  // Multi-select suggestion chips for onboarding Step 3 (Roles, Locations, Companies)
  const parseChipCsv = (val) => String(val || "").split(",").map((x) => x.trim()).filter(Boolean);

  function syncOnboardingChips() {
    document.querySelectorAll("[data-chip-target]").forEach((group) => {
      const input = document.getElementById(group.dataset.chipTarget);
      if (!input) return;
      const selected = new Set(parseChipCsv(input.value).map((s) => s.toLowerCase()));
      group.querySelectorAll(".ob-chip").forEach((chip) => {
        const val = chip.dataset.val || "";
        const isActive = selected.has(val.toLowerCase());
        chip.classList.toggle("bg-indigo-600", isActive);
        chip.classList.toggle("text-white", isActive);
        chip.classList.toggle("border-indigo-600", isActive);
        const label = chip.textContent.replace(/^[+✓]\s*/, "");
        chip.textContent = `${isActive ? "✓" : "+"} ${label}`;
      });
    });
  }

  document.querySelectorAll("[data-chip-target]").forEach((group) => {
    const input = document.getElementById(group.dataset.chipTarget);
    if (input) {
      input.addEventListener("input", syncOnboardingChips);
    }
    group.querySelectorAll(".ob-chip").forEach((chip) => {
      chip.addEventListener("click", () => {
        const val = chip.dataset.val;
        if (!input || !val) return;
        const items = parseChipCsv(input.value);
        const existsIdx = items.findIndex((item) => item.toLowerCase() === val.toLowerCase());
        if (existsIdx >= 0) {
          items.splice(existsIdx, 1);
        } else {
          items.push(val);
        }
        input.value = items.join(", ");
        syncOnboardingChips();
      });
    });
  });
  syncOnboardingChips();

  if (btnCloseOnboarding) {
    btnCloseOnboarding.addEventListener("click", () => modalOnboarding.classList.add("hidden"));
  }

  // ==========================================
  // Profile & Resume Editor Modal
  // ==========================================
  function fillProfileModalFromData(p, isExtractedShape = false) {
    const pers = isExtractedShape ? p : (p.personal || {});
    document.getElementById("profName").value = pers.name || "";
    document.getElementById("profEmail").value = pers.email || "";
    document.getElementById("profPhone").value = pers.phone || "";
    document.getElementById("profLocation").value = pers.location || "";
    document.getElementById("profLinkedin").value = pers.linkedin_url || "";
    document.getElementById("profGithub").value = pers.github_url || "";

    document.getElementById("profRole").value = p.current_role || "";
    document.getElementById("profCompany").value = p.current_company || "";
    document.getElementById("profExpYears").value = p.total_experience_years || "";

    const eduList = isExtractedShape ? (p.education || []) : (pers.education || []);
    const edu0 = eduList[0] || {};
    document.getElementById("profDegree").value = edu0.degree || "";
    document.getElementById("profInstitution").value = edu0.institution || "";
    const periodEl = document.getElementById("profEduPeriod");
    if (periodEl) periodEl.value = edu0.period || edu0.score || "";

    document.getElementById("profSkills").value = (p.skills || []).join(", ");
    document.getElementById("profCerts").value = (p.certifications || []).join(", ");
    document.getElementById("profHighlights").value = (p.highlights || []).join("\n");
    if (Array.isArray(p.experience)) {
      state.extractedExperience = p.experience;
    }
  }

  btnOpenProfile.addEventListener("click", async () => {
    try {
      const res = await fetch("/api/profile");
      const data = await res.json();
      if (data.success && data.profile) {
        state.profile = data.profile;
        state.rawResumeText = data.profile.raw_resume_text || "";
        state.extractedExperience = Array.isArray(data.profile.experience) ? data.profile.experience : [];
        fillProfileModalFromData(data.profile, false);
      }
    } catch (e) {}
    modalProfile.classList.remove("hidden");
  });

  btnCloseProfile.addEventListener("click", () => modalProfile.classList.add("hidden"));
  btnCancelProfile.addEventListener("click", () => modalProfile.classList.add("hidden"));

  if (btnProfUpload && profResumeFile) {
    btnProfUpload.addEventListener("click", () => profResumeFile.click());
  }
  if (profResumeFile) {
    profResumeFile.addEventListener("change", async (e) => {
      const file = e.target.files && e.target.files[0];
      if (file) {
        await handleResumeUploadFile(file, "profile");
        profResumeFile.value = "";
      }
    });
  }

  btnSaveProfile.addEventListener("click", async () => {
    const splitCsv = (val) => val.split(",").map(x => x.trim()).filter(Boolean);
    const splitLines = (val) => val.split("\n").map(x => x.trim()).filter(Boolean);
    const nameVal = document.getElementById("profName").value.trim();
    if (!nameVal) {
      showToast("Full name is required.", "error");
      return;
    }

    const deg = document.getElementById("profDegree").value.trim();
    const inst = document.getElementById("profInstitution").value.trim();
    const periodEl = document.getElementById("profEduPeriod");
    const per = periodEl ? periodEl.value.trim() : "";
    const prevEduScore = ((state.profile.personal || {}).education || [{}])[0].score || "";

    const payload = {
      personal: {
        name: nameVal,
        email: document.getElementById("profEmail").value.trim(),
        phone: document.getElementById("profPhone").value.trim(),
        location: document.getElementById("profLocation").value.trim(),
        linkedin_url: document.getElementById("profLinkedin").value.trim(),
        github_url: document.getElementById("profGithub").value.trim(),
        education: (deg || inst) ? [{ degree: deg, institution: inst, period: per, score: prevEduScore }] : []
      },
      current_role: document.getElementById("profRole").value.trim(),
      current_company: document.getElementById("profCompany").value.trim(),
      total_experience_years: parseNumOr(document.getElementById("profExpYears").value, 0),
      skills: splitCsv(document.getElementById("profSkills").value),
      certifications: splitCsv(document.getElementById("profCerts").value),
      highlights: splitLines(document.getElementById("profHighlights").value),
      experience: state.extractedExperience || [],
      raw_resume_text: state.rawResumeText || state.profile.raw_resume_text || ""
    };

    try {
      const res = await fetch("/api/profile", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });
      const data = await res.json();
      if (data.success) {
        if (data.profile) state.profile = data.profile;
        modalProfile.classList.add("hidden");
        updateHeroGreeting(nameVal);
        await loadSettings();
        showToast("Profile updated! Re-scoring live jobs...", "success");
        await runLiveScan(true);
      } else {
        showToast(data.error || "Failed to update profile", "error");
      }
    } catch (e) {
      showToast("Error saving profile", "error");
    }
  });

  // ==========================================
  // API Helpers
  // ==========================================
  async function loadSettings() {
    try {
      const res = await fetch("/api/settings");
      const data = await res.json();
      if (data.success && data.settings) {
        state.onboardingComplete = Boolean(data.onboarding_complete);
        applySettingsToUI(data.settings);
        const thresh = parseInt(data.settings.match_score_threshold ?? 60, 10);
        if (!Number.isNaN(thresh)) {
          state.filters.minScore = thresh;
          scoreFilter.value = thresh;
          scoreFilterVal.innerText = `${thresh}%`;
        }
      }
      return data;
    } catch (e) {
      return null;
    }
  }

  async function fetchStats() {
    try {
      const res = await fetch("/api/stats");
      const data = await res.json();
      if (data.success) {
        state.stats = data.stats;
        updateStatsUI();
      }
    } catch (e) {
      console.error("Failed to load stats", e);
    }
  }

  async function fetchJobs(resetPagination = true) {
    if (resetPagination) state.visibleJobsLimit = 24;
    try {
      const { search, location, companies, minScore, maxAgeDays, sort } = state.filters;
      const params = new URLSearchParams({
        min_score: minScore,
        search,
        location,
        company: (companies || []).join(","),
        max_age_days: maxAgeDays || 0,
        sort: sort || "newest"
      });
      const res = await fetch(`/api/jobs?${params}`);
      const data = await res.json();
      if (data.success) {
        state.jobs = data.jobs;
        state.totalDiscovered = data.total_discovered ?? data.jobs.length;
        state.companies = Array.isArray(data.available_companies)
          ? data.available_companies
          : Array.from(new Set(data.jobs.map(j => j.company).filter(Boolean))).sort();
        if (state.companies.length > 0 && state.filters.companies.length > 0) {
          const availSet = new Set(state.companies);
          state.filters.companies = state.filters.companies.filter(c => availSet.has(c));
        }
        updateCompanyDropdown();
        renderJobs();
        updateStatsUI();
      }
    } catch (e) {
      console.error("Failed to fetch jobs", e);
    }
  }

  async function fetchApplications(silent = false) {
    try {
      const res = await fetch("/api/applications");
      const data = await res.json();
      if (data.success) {
        state.applications = data.applications;
        if (data.stats) state.stats = { ...state.stats, ...data.stats };
        renderTracker();
        updateStatsUI();
      }
    } catch (e) {
      if (!silent) console.error("Failed to fetch applications", e);
    }
  }

  // ==========================================
  // Visual Helpers
  // ==========================================
  function updateStatsUI() {
    document.getElementById("statDiscovered").innerText = state.stats.total_discovered || state.jobs.length;
    document.getElementById("statHighMatch").innerText = state.stats.high_matches || 0;
    document.getElementById("statApplied").innerText = state.stats.applied || 0;
    document.getElementById("statInterview").innerText = state.stats.interviewing || 0;
    document.getElementById("statOffers").innerText = state.stats.offers || 0;
    badgeNewJobs.innerText = state.jobs.length;
    badgeTracker.innerText = state.stats.total_pipeline || state.applications.length;

    const dueCount = state.applications.filter(a => a.follow_up_due).length;
    const alertEl = document.getElementById("heroFollowUpAlert");
    if (alertEl) {
      if (dueCount > 0) {
        alertEl.innerText = `⏰ ${dueCount} Follow-up${dueCount > 1 ? "s" : ""} Due`;
        alertEl.classList.remove("hidden");
        alertEl.onclick = () => tabTracker.click();
      } else {
        alertEl.classList.add("hidden");
      }
    }
  }

  function updateCompanyDropdown() {
    const allCompanies = Array.isArray(state.companies) ? [...state.companies].sort() : [];
    const selectedSet = new Set(state.filters.companies || []);
    const filterTerm = (companyFilterSearch?.value || "").trim().toLowerCase();

    if (companyFilterLabel) {
      if (selectedSet.size === 0) {
        companyFilterLabel.innerText = `All Companies (${allCompanies.length})`;
      } else if (selectedSet.size === 1) {
        companyFilterLabel.innerText = Array.from(selectedSet)[0];
      } else {
        companyFilterLabel.innerText = `${selectedSet.size} Companies Selected`;
      }
    }

    if (!companyFilterList) return;
    const filtered = filterTerm
      ? allCompanies.filter(c => c.toLowerCase().includes(filterTerm))
      : allCompanies;

    if (filtered.length === 0) {
      companyFilterList.innerHTML = `<div class="px-2 py-2 text-[11px] text-t-muted text-center">No matching companies</div>`;
      return;
    }

    companyFilterList.innerHTML = filtered.map(c => {
      const checked = selectedSet.has(c) ? "checked" : "";
      const cEsc = escapeHtml(c);
      return `
        <label class="flex items-center gap-2 px-2 py-1.5 rounded-lg hover:bg-indigo-500/10 cursor-pointer select-none">
          <input type="checkbox" value="${cEsc}" ${checked} class="company-cb accent-indigo-600 rounded cursor-pointer">
          <span class="truncate text-t-primary font-medium">${cEsc}</span>
        </label>
      `;
    }).join("");
  }

  function formatPostedBadge(job) {
    const raw = String(job.posted_at || job.posted_date || "").trim();
    if (!raw || raw.toLowerCase() === "recent") {
      return { label: "Date Posted: Recent", cls: "bg-slate-500/10 border-slate-500/20 text-t-muted" };
    }
    const isoMatch = raw.match(/^(\d{4}-\d{2}-\d{2})/);
    if (!isoMatch) {
      return { label: `Posted: ${raw}`, cls: "bg-slate-500/10 border-slate-500/20 text-t-muted" };
    }
    const [y, m, d] = isoMatch[1].split("-").map(Number);
    const postedDt = new Date(y, m - 1, d);
    const now = new Date();
    const todayDt = new Date(now.getFullYear(), now.getMonth(), now.getDate());
    const diffDays = Math.round((todayDt - postedDt) / 86400000);
    const shortDate = postedDt.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });

    if (diffDays <= 0) {
      return { label: `Posted: Today (${shortDate})`, cls: "bg-emerald-500/15 border-emerald-500/30 text-emerald-600 font-bold" };
    }
    if (diffDays === 1) {
      return { label: `Posted: Yesterday (${shortDate})`, cls: "bg-emerald-500/10 border-emerald-500/25 text-emerald-600 font-semibold" };
    }
    if (diffDays <= 7) {
      return { label: `Posted: ${diffDays}d ago (${shortDate})`, cls: "bg-indigo-500/10 border-indigo-500/25 text-indigo-500 font-semibold" };
    }
    return { label: `Posted: ${shortDate} (${diffDays}d ago)`, cls: "bg-slate-500/10 border-slate-500/20 text-t-muted" };
  }

  function getCompanyAvatarClass(comp) {
    const c = (comp || "").toLowerCase();
    if (c.includes("amazon")) return "comp-avatar-amazon";
    if (c.includes("stripe")) return "comp-avatar-stripe";
    if (c.includes("mongodb")) return "comp-avatar-mongodb";
    if (c.includes("okta")) return "comp-avatar-okta";
    if (c.includes("elastic")) return "comp-avatar-elastic";
    if (c.includes("gitlab")) return "comp-avatar-gitlab";
    if (c.includes("reddit")) return "comp-avatar-reddit";
    if (c.includes("spotify")) return "comp-avatar-spotify";
    if (c.includes("datadog")) return "comp-avatar-datadog";
    if (c.includes("cloudflare")) return "comp-avatar-cloudflare";
    if (c.includes("coinbase")) return "comp-avatar-coinbase";
    if (c.includes("airbnb")) return "comp-avatar-airbnb";
    return "comp-avatar-default";
  }

  function getSkillTagClass(skill) {
    const s = (skill || "").toLowerCase();
    if (s.includes("sql") || s.includes("postgres") || s.includes("mysql")) return "skill-tag-sql";
    if (s.includes("python") || s.includes("java") || s.includes("js") || s.includes("react")) return "skill-tag-python";
    if (s.includes("bi") || s.includes("tableau") || s.includes("figma")) return "skill-tag-bi";
    if (s.includes("analytic") || s.includes("kpi") || s.includes("ml") || s.includes("ai")) return "skill-tag-analytics";
    if (s.includes("aws") || s.includes("cloud") || s.includes("docker") || s.includes("kubernetes")) return "skill-tag-cloud";
    return "skill-tag-default";
  }

  function buildMatchRingSvg(score) {
    const radius = 16;
    const circumference = 2 * Math.PI * radius;
    const offset = circumference - (Math.min(score, 100) / 100) * circumference;
    const strokeColor = score >= 85 ? "#10b981" : (score >= 70 ? "#6366f1" : "#f59e0b");
    return `
      <div class="relative w-11 h-11 flex items-center justify-center flex-shrink-0" title="Profile Match Score: ${score}%">
        <svg class="w-11 h-11 -rotate-90" viewBox="0 0 40 40">
          <circle cx="20" cy="20" r="${radius}" fill="none" stroke="currentColor" stroke-opacity="0.12" stroke-width="3.5"></circle>
          <circle cx="20" cy="20" r="${radius}" fill="none" stroke="${strokeColor}" stroke-width="3.5"
                  stroke-dasharray="${circumference.toFixed(1)}" stroke-dashoffset="${offset.toFixed(1)}" stroke-linecap="round"></circle>
        </svg>
        <span class="absolute text-[10px] font-extrabold text-t-primary">${score}%</span>
      </div>
    `;
  }

  function renderEmptyState() {
    jobsGrid.innerHTML = "";
    jobsEmptyState.classList.remove("hidden");
    const total = state.totalDiscovered || 0;
    const { search, location, companies, minScore, maxAgeDays } = state.filters;

    if (total === 0) {
      jobsEmptyTitle.innerText = "No job listings in your local vault yet";
      jobsEmptyMsg.innerText = "Click '⚡ Scan Live Jobs' to fetch fresh openings matching your profile, or review your Target Roles, Locations, and Work Authorization in ⚙️ Preferences.";
      jobsEmptyActions.innerHTML = `
        <button id="btnEmptyScan" type="button" class="px-4 py-2 bg-gradient-to-r from-indigo-600 to-purple-600 text-white font-bold text-xs rounded-xl shadow-md">⚡ Scan Live Jobs</button>
        <button id="btnEmptyPrefs" type="button" class="px-4 py-2 themed-card hover:border-indigo-400 font-bold text-xs rounded-xl">⚙️ Edit Preferences</button>
      `;
    } else {
      const reasons = [];
      if (minScore > 0) reasons.push(`Min Match ≥ ${minScore}%`);
      if (companies && companies.length > 0) reasons.push(`Companies: ${companies.join(", ")}`);
      if (location) reasons.push(`Location: "${location}"`);
      if (maxAgeDays > 0) reasons.push(`Posted within ${maxAgeDays} day(s)`);
      if (search) reasons.push(`Search: "${search}"`);

      jobsEmptyTitle.innerText = `No jobs match your current filters (${total} available in vault)`;
      jobsEmptyMsg.innerText = reasons.length
        ? `Active filters hiding results: ${reasons.join(" • ")}. Try tweaking or resetting these filters, or adjusting your Target Roles / Locations / Work Authorization in ⚙️ Preferences.`
        : `Try tweaking your Target Roles, Locations, or Work Authorization in ⚙️ Preferences and rescanning.`;

      let actionsHtml = `<button id="btnEmptyReset" type="button" class="px-4 py-2 bg-indigo-600 hover:bg-indigo-500 text-white font-bold text-xs rounded-xl shadow-sm">✨ Reset All Filters</button>`;
      if (minScore > 40) {
        actionsHtml += `<button id="btnEmptyLowerScore" type="button" class="px-4 py-2 themed-card hover:border-emerald-400 text-emerald-600 font-bold text-xs rounded-xl">📉 Lower Min Match to 40%</button>`;
      }
      actionsHtml += `<button id="btnEmptyPrefs" type="button" class="px-4 py-2 themed-card hover:border-indigo-400 font-bold text-xs rounded-xl">⚙️ Tweak Preferences</button>`;
      jobsEmptyActions.innerHTML = actionsHtml;
    }

    const scanBtn = jobsEmptyActions.querySelector("#btnEmptyScan");
    if (scanBtn) scanBtn.addEventListener("click", () => runLiveScan(false));
    const prefsBtn = jobsEmptyActions.querySelector("#btnEmptyPrefs");
    if (prefsBtn) prefsBtn.addEventListener("click", () => btnOpenSettings.click());
    const resetBtn = jobsEmptyActions.querySelector("#btnEmptyReset");
    if (resetBtn) {
      resetBtn.addEventListener("click", () => {
        state.filters = { search: "", location: "", companies: [], minScore: 0, maxAgeDays: 0, sort: "newest" };
        searchInput.value = "";
        if (companyFilterSearch) companyFilterSearch.value = "";
        if (ageFilter) ageFilter.value = "0";
        if (sortFilter) sortFilter.value = "newest";
        scoreFilter.value = 0;
        scoreFilterVal.innerText = "0%";
        document.querySelectorAll(".loc-chip").forEach(c => c.classList.remove("active"));
        const allChip = document.querySelector('.loc-chip[data-loc=""]');
        if (allChip) allChip.classList.add("active");
        updateCompanyDropdown();
        fetchJobs(true);
      });
    }
    const lowerBtn = jobsEmptyActions.querySelector("#btnEmptyLowerScore");
    if (lowerBtn) {
      lowerBtn.addEventListener("click", () => {
        state.filters.minScore = 40;
        scoreFilter.value = 40;
        scoreFilterVal.innerText = "40%";
        fetchJobs(true);
      });
    }
  }

  function renderJobs() {
    if (state.jobs.length === 0) {
      renderEmptyState();
      return;
    }
    jobsEmptyState.classList.add("hidden");

    const visibleJobs = state.jobs.slice(0, state.visibleJobsLimit);
    const hasMore = state.jobs.length > state.visibleJobsLimit;
    const userSkills = Array.isArray(state.settings.skills) && state.settings.skills.length
      ? state.settings.skills
      : ["Python", "SQL", "JavaScript", "React", "AWS", "Docker", "Analytics"];

    const cardsHtml = visibleJobs.map(job => {
      const score = job.match_score || 0;
      const reasons = Array.isArray(job.match_reasons) ? job.match_reasons.slice(0, 2) : [];
      const avatarClass = getCompanyAvatarClass(job.company);
      const descSearch = `${job.title || ""} ${job.description || ""}`.toLowerCase();
      const skillsFound = userSkills.filter(s => s && descSearch.includes(s.toLowerCase())).slice(0, 5);
      const isRemote = (job.location || "").toLowerCase().includes("remote");
      const postedBadge = formatPostedBadge(job);
      const jidEsc = escapeHtml(job.job_id);

      return `
        <div class="job-card p-5 flex flex-col justify-between" data-id="${jidEsc}">
          <div>
            <div class="flex items-center justify-between gap-2 mb-3">
              <div class="flex items-center gap-2.5 min-w-0">
                <span class="w-10 h-10 rounded-xl ${avatarClass} font-extrabold text-xs flex items-center justify-center flex-shrink-0">
                  ${escapeHtml((job.company || "CO").substring(0, 2).toUpperCase())}
                </span>
                <div class="min-w-0">
                  <span class="font-bold text-sm text-t-primary block leading-tight truncate">${escapeHtml(job.company)}</span>
                  <span class="text-[10px] text-t-muted font-mono block truncate">${jidEsc}</span>
                </div>
              </div>
              ${buildMatchRingSvg(score)}
            </div>

            <h3 class="font-extrabold text-base text-t-primary hover:text-indigo-500 transition-colors line-clamp-2 leading-snug cursor-pointer" data-open-drawer="${jidEsc}">
              ${escapeHtml(job.title)}
            </h3>

            <div class="flex flex-wrap items-center gap-1.5 mt-3">
              <span class="px-2.5 py-1 rounded-lg bg-sky-500/10 border border-sky-500/25 text-[11px] text-sky-600 font-semibold">
                ${isRemote ? "🌍" : "📍"} ${escapeHtml(job.location || "Remote")}
              </span>
              <span class="px-2.5 py-1 rounded-lg bg-emerald-500/10 border border-emerald-500/25 text-[11px] text-emerald-600 font-bold">
                💰 ${escapeHtml(job.salary || "Not Disclosed")}
              </span>
              <span class="px-2.5 py-1 rounded-lg border text-[11px] ${postedBadge.cls}">
                📅 ${escapeHtml(postedBadge.label)}
              </span>
            </div>

            ${skillsFound.length > 0 ? `
              <div class="flex flex-wrap gap-1.5 mt-2.5">
                ${skillsFound.map(sk => `<span class="px-2 py-0.5 text-[10px] font-bold rounded-md ${getSkillTagClass(sk)}">${escapeHtml(sk)}</span>`).join("")}
              </div>
            ` : ""}

            ${reasons.length > 0 ? `
              <p class="match-drivers-box text-[11px] mt-3 p-2.5 rounded-xl leading-relaxed">
                🎯 <strong class="text-t-primary">Match Fit:</strong> ${escapeHtml(reasons.join(" • "))}
              </p>
            ` : ""}
          </div>

          <div class="border-t border-slate-500/15 pt-4 mt-4 flex flex-col gap-2">
            <a href="${escapeHtml(safeUrl(job.url))}" target="_blank" rel="noopener noreferrer" data-apply-click="${jidEsc}"
               class="btn-apply-gradient w-full py-2.5 text-xs rounded-xl text-center flex items-center justify-center gap-1.5">
              <span>Apply Now (Direct Portal)</span>
              <span>↗</span>
            </a>

            <div class="grid grid-cols-3 gap-1.5">
              <button data-apply-modal="${jidEsc}" class="btn-act-apply py-1.5 px-2 rounded-lg text-[11px] font-bold transition-all text-center">
                ✅ Applied
              </button>
              <button data-open-drawer="${jidEsc}" class="btn-act-prep py-1.5 px-2 rounded-lg text-[11px] font-bold transition-all text-center">
                📄 Copilot Prep
              </button>
              <button data-dismiss-job="${jidEsc}" class="btn-act-pass py-1.5 px-2 rounded-lg text-[11px] font-bold transition-all text-center">
                ✕ Pass
              </button>
            </div>
          </div>
        </div>
      `;
    }).join("");

    let loadMoreBtn = "";
    if (hasMore) {
      const remaining = state.jobs.length - state.visibleJobsLimit;
      loadMoreBtn = `
        <div class="col-span-full text-center py-6">
          <button id="btnLoadMore" class="px-6 py-2.5 themed-card hover:border-indigo-400 text-indigo-500 font-bold text-xs rounded-xl shadow-sm transition-all">
            Show Next 24 Jobs (${remaining} remaining) ↓
          </button>
        </div>
      `;
    }

    jobsGrid.innerHTML = cardsHtml + loadMoreBtn;
    const btnMore = document.getElementById("btnLoadMore");
    if (btnMore) {
      btnMore.addEventListener("click", () => {
        state.visibleJobsLimit += 24;
        renderJobs();
      });
    }
  }

  jobsGrid.addEventListener("click", (e) => {
    const drawerEl = e.target.closest("[data-open-drawer]");
    if (drawerEl) return openAssetDrawer(drawerEl.dataset.openDrawer);
    const applyModalEl = e.target.closest("[data-apply-modal]");
    if (applyModalEl) return openApplyModal(applyModalEl.dataset.applyModal);
    const dismissEl = e.target.closest("[data-dismiss-job]");
    if (dismissEl) return dismissJob(dismissEl.dataset.dismissJob);
    const applyClickEl = e.target.closest("[data-apply-click]");
    if (applyClickEl) return handleApplyClick(applyClickEl.dataset.applyClick);
  });

  function renderTracker() {
    const apps = state.applications;
    const stages = {
      Identified: document.getElementById("colIdentified"),
      Tailored: document.getElementById("colTailored"),
      Applied: document.getElementById("colApplied"),
      Screening: document.getElementById("colScreening"),
      Interview: document.getElementById("colInterview"),
      Offer: document.getElementById("colOffer")
    };
    const colHtml = { Identified: [], Tailored: [], Applied: [], Screening: [], Interview: [], Offer: [] };
    const counts = { Identified: 0, Tailored: 0, Applied: 0, Screening: 0, Interview: 0, Offer: 0 };

    apps.forEach(app => {
      let stageKey = "Identified";
      if (app.status === "Tailored") stageKey = "Tailored";
      else if (app.status === "Applied") stageKey = "Applied";
      else if (app.status === "Screening") stageKey = "Screening";
      else if (app.status === "Interview Scheduled" || app.status === "Technical Round" || app.status === "Technical Interview" || app.status === "Final Interview") stageKey = "Interview";
      else if (app.status === "Offer") stageKey = "Offer";

      counts[stageKey]++;
      const avatarClass = getCompanyAvatarClass(app.company);
      const jidEsc = escapeHtml(app.job_id);
      const followBadge = app.follow_up_due
        ? `<span class="px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-500 text-[9px] font-extrabold">⏰ Follow-Up Due (${app.days_since_update}d)</span>`
        : "";
      const interviewBadge = app.interview_date
        ? `<span class="px-1.5 py-0.5 rounded bg-purple-500/20 text-purple-500 text-[9px] font-extrabold">📅 ${escapeHtml(app.interview_date)}</span>`
        : "";

      colHtml[stageKey].push(`
        <div class="kanban-item p-3.5 text-xs space-y-2.5" data-id="${jidEsc}">
          <div class="flex items-center justify-between gap-2">
            <div class="flex items-center gap-2 min-w-0">
              <span class="w-6 h-6 rounded-lg ${avatarClass} font-bold text-[10px] flex items-center justify-center flex-shrink-0">
                ${escapeHtml((app.company || "CO").substring(0, 2).toUpperCase())}
              </span>
              <span class="font-bold text-t-primary text-xs truncate">${escapeHtml(app.company)}</span>
            </div>
            <span class="text-[10px] text-t-muted font-mono">${escapeHtml((app.date_added || "").split(" ")[0])}</span>
          </div>
          <p class="font-semibold text-t-secondary line-clamp-2 leading-snug">${escapeHtml(app.title)}</p>
          <div class="flex flex-wrap gap-1">${followBadge}${interviewBadge}</div>
          <div class="flex items-center justify-between text-[11px] text-t-muted">
            <span class="truncate">📍 ${escapeHtml(app.location || "Remote")}</span>
            <a href="${escapeHtml(safeUrl(app.url))}" target="_blank" rel="noopener noreferrer" class="text-indigo-500 font-bold hover:underline flex-shrink-0">Link ↗</a>
          </div>
          <div class="pt-2 border-t border-slate-500/15 flex items-center justify-between gap-1.5">
            <select data-status-select="${jidEsc}" class="themed-input text-[11px] font-semibold rounded-lg px-2 py-1 w-full cursor-pointer">
              <option value="Identified" ${app.status === "Identified" ? "selected" : ""}>🔍 Identified</option>
              <option value="Tailored" ${app.status === "Tailored" ? "selected" : ""}>📄 Tailored</option>
              <option value="Applied" ${app.status === "Applied" ? "selected" : ""}>🚀 Applied</option>
              <option value="Screening" ${app.status === "Screening" ? "selected" : ""}>📞 Screening</option>
              <option value="Interview Scheduled" ${app.status === "Interview Scheduled" ? "selected" : ""}>🎯 Interview</option>
              <option value="Offer" ${app.status === "Offer" ? "selected" : ""}>🏆 Offer</option>
              <option value="Rejected" ${app.status === "Rejected" ? "selected" : ""}>✕ Closed</option>
            </select>
            <button data-edit-app="${jidEsc}" class="px-2 py-1 bg-amber-500/15 text-amber-500 rounded-lg text-[10px] font-bold" title="Notes &amp; Date">📝</button>
            <button data-open-drawer="${jidEsc}" class="px-2 py-1 bg-indigo-500/15 text-indigo-500 rounded-lg text-[10px] font-bold" title="Copilot Prep">📄</button>
          </div>
        </div>
      `);
    });

    for (const [key, el] of Object.entries(stages)) {
      el.innerHTML = colHtml[key].join("");
    }

    document.getElementById("colCountIdentified").innerText = counts.Identified;
    document.getElementById("colCountTailored").innerText = counts.Tailored;
    document.getElementById("colCountApplied").innerText = counts.Applied;
    document.getElementById("colCountScreening").innerText = counts.Screening;
    document.getElementById("colCountInterview").innerText = counts.Interview;
    document.getElementById("colCountOffer").innerText = counts.Offer;

    const tableBody = document.getElementById("trackerTableBody");
    tableBody.innerHTML = apps.map(app => {
      const jidEsc = escapeHtml(app.job_id);
      return `
      <tr class="hover:bg-indigo-500/5 transition-colors">
        <td class="px-4 py-3 font-bold text-t-primary">${escapeHtml(app.company)}</td>
        <td class="px-4 py-3">
          <div class="font-semibold text-t-primary">${escapeHtml(app.title)}</div>
          <span class="text-[10px] text-t-muted font-mono">${jidEsc}</span>
          ${app.follow_up_due ? `<span class="ml-1 px-1.5 py-0.5 bg-amber-500/20 text-amber-500 rounded text-[9px] font-bold">⏰ Follow-Up Due</span>` : ""}
        </td>
        <td class="px-4 py-3 text-t-secondary">${escapeHtml(app.location || "Remote")}</td>
        <td class="px-4 py-3">
          <select data-status-select="${jidEsc}" class="themed-input text-xs font-semibold rounded-lg px-2.5 py-1 cursor-pointer">
            <option value="Identified" ${app.status === "Identified" ? "selected" : ""}>🔍 Identified</option>
            <option value="Tailored" ${app.status === "Tailored" ? "selected" : ""}>📄 Tailored</option>
            <option value="Applied" ${app.status === "Applied" ? "selected" : ""}>🚀 Applied</option>
            <option value="Screening" ${app.status === "Screening" ? "selected" : ""}>📞 Screening</option>
            <option value="Interview Scheduled" ${app.status === "Interview Scheduled" ? "selected" : ""}>🎯 Interview</option>
            <option value="Offer" ${app.status === "Offer" ? "selected" : ""}>🏆 Offer</option>
            <option value="Rejected" ${app.status === "Rejected" ? "selected" : ""}>✕ Closed</option>
          </select>
        </td>
        <td class="px-4 py-3 text-t-muted">
          ${app.interview_date ? `<div class="text-purple-500 font-bold">📅 ${escapeHtml(app.interview_date)}</div>` : ""}
          <div>${escapeHtml(app.last_updated)}</div>
        </td>
        <td class="px-4 py-3">
          <div class="flex items-center gap-1.5">
            <a href="${escapeHtml(safeUrl(app.url))}" target="_blank" rel="noopener noreferrer" class="px-2.5 py-1 bg-sky-500/15 text-sky-500 font-bold rounded-lg text-xs">Link ↗</a>
            <button data-edit-app="${jidEsc}" class="px-2.5 py-1 bg-amber-500/15 text-amber-500 font-bold rounded-lg text-xs">Notes</button>
            <button data-open-drawer="${jidEsc}" class="px-2.5 py-1 bg-indigo-500/15 text-indigo-500 font-bold rounded-lg text-xs">Prep</button>
          </div>
        </td>
      </tr>`;
    }).join("");
  }

  viewTracker.addEventListener("click", (e) => {
    const editBtn = e.target.closest("[data-edit-app]");
    if (editBtn) return openEditAppModal(editBtn.dataset.editApp);
    const drawerBtn = e.target.closest("[data-open-drawer]");
    if (drawerBtn) return openAssetDrawer(drawerBtn.dataset.openDrawer);
  });

  viewTracker.addEventListener("change", (e) => {
    const sel = e.target.closest("[data-status-select]");
    if (sel) updateAppStatus(sel.dataset.statusSelect, sel.value);
  });

  // ==========================================
  // Quick Filter Presets
  // ==========================================
  function applyLocationQuickPreset(loc) {
    const thresh = parseInt(state.settings.match_score_threshold ?? 60, 10);
    state.filters.location = loc;
    state.filters.minScore = thresh;
    scoreFilter.value = thresh;
    scoreFilterVal.innerText = `${thresh}%`;
    document.querySelectorAll(".loc-chip").forEach(c => {
      c.classList.toggle("active", c.dataset.loc === loc);
    });
    if (state.activeTab !== "newJobs") tabNewJobs.click();
    fetchJobs(true);
  }

  window.applyQuickPreset = function(preset) {
    const thresh = parseInt(state.settings.match_score_threshold ?? 60, 10);
    document.querySelectorAll(".loc-chip").forEach(c => c.classList.remove("active"));
    if (preset === "top90") {
      state.filters.minScore = 90;
      state.filters.location = "";
      scoreFilter.value = 90;
      scoreFilterVal.innerText = "90%";
      const allChip = document.querySelector('.loc-chip[data-loc=""]');
      if (allChip) allChip.classList.add("active");
    } else if (preset === "remote") {
      return applyLocationQuickPreset("Remote");
    } else {
      state.filters = { search: "", location: "", companies: [], minScore: thresh, maxAgeDays: 0, sort: "newest" };
      searchInput.value = "";
      if (companyFilterSearch) companyFilterSearch.value = "";
      if (ageFilter) ageFilter.value = "0";
      if (sortFilter) sortFilter.value = "newest";
      updateCompanyDropdown();
      scoreFilter.value = thresh;
      scoreFilterVal.innerText = `${thresh}%`;
      const allChip = document.querySelector('.loc-chip[data-loc=""]');
      if (allChip) allChip.classList.add("active");
    }
    if (state.activeTab !== "newJobs") tabNewJobs.click();
    fetchJobs(true);
  };

  // ==========================================
  // Live Job Scan (On-Demand)
  // ==========================================
  async function runLiveScan(clearExisting = false) {
    btnScanJobs.disabled = true;
    scanSpinner.classList.remove("hidden");
    scanBtnText.innerText = "Scanning Boards...";
    try {
      const res = await fetch("/api/scan", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ clear_existing: clearExisting })
      });
      const data = await res.json();
      if (data.success) {
        await Promise.all([fetchStats(), fetchJobs(true), fetchApplications(true)]);
        showToast(`Scan complete! ${state.jobs.length} matching roles ready`, "success");
      } else {
        showToast(data.message || "Scan already running", "info");
      }
    } catch (e) {
      showToast("Error executing live scan.", "error");
    } finally {
      btnScanJobs.disabled = false;
      scanSpinner.classList.add("hidden");
      scanBtnText.innerText = "⚡ Scan Live Jobs";
    }
  }

  btnScanJobs.addEventListener("click", () => runLiveScan(false));

  // Tabs & Navigation
  function updateTabBadges(active) {
    if (active === "newJobs") {
      badgeNewJobs.className = "px-2 py-0.5 text-[10px] bg-white/25 text-white rounded-full font-extrabold";
      badgeTracker.className = "px-2 py-0.5 text-[10px] bg-amber-500/20 text-amber-600 rounded-full font-extrabold";
    } else {
      badgeTracker.className = "px-2 py-0.5 text-[10px] bg-white/25 text-white rounded-full font-extrabold";
      badgeNewJobs.className = "px-2 py-0.5 text-[10px] bg-sky-500/20 text-sky-600 rounded-full font-extrabold";
    }
  }

  tabNewJobs.addEventListener("click", () => {
    if (state.activeTab === "newJobs") return;
    state.activeTab = "newJobs";
    tabNewJobs.classList.add("active");
    tabTracker.classList.remove("active");
    updateTabBadges("newJobs");
    viewNewJobs.classList.remove("hidden");
    viewTracker.classList.add("hidden");
    trackerViewControls.classList.add("hidden");
  });

  tabTracker.addEventListener("click", () => {
    if (state.activeTab === "tracker") return;
    state.activeTab = "tracker";
    tabTracker.classList.add("active");
    tabNewJobs.classList.remove("active");
    updateTabBadges("tracker");
    viewTracker.classList.remove("hidden");
    viewNewJobs.classList.add("hidden");
    trackerViewControls.classList.remove("hidden");
    renderTracker();
    fetchApplications(true);
  });

  btnViewKanban.addEventListener("click", () => {
    btnViewKanban.className = "px-3 py-1 rounded-lg bg-indigo-600 text-white font-semibold shadow-sm";
    btnViewTable.className = "px-3 py-1 rounded-lg text-t-secondary font-semibold";
    kanbanContainer.classList.remove("hidden");
    tableContainer.classList.add("hidden");
  });

  btnViewTable.addEventListener("click", () => {
    btnViewTable.className = "px-3 py-1 rounded-lg bg-indigo-600 text-white font-semibold shadow-sm";
    btnViewKanban.className = "px-3 py-1 rounded-lg text-t-secondary font-semibold";
    tableContainer.classList.remove("hidden");
    kanbanContainer.classList.add("hidden");
  });

  let searchDebounce;
  searchInput.addEventListener("input", (e) => {
    clearTimeout(searchDebounce);
    searchDebounce = setTimeout(() => {
      state.filters.search = e.target.value.trim();
      fetchJobs(true);
    }, 200);
  });

  if (companyFilterBtn && companyFilterMenu) {
    companyFilterBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      companyFilterMenu.classList.toggle("hidden");
    });
    document.addEventListener("click", (e) => {
      if (companyFilterWrap && !companyFilterWrap.contains(e.target)) {
        companyFilterMenu.classList.add("hidden");
      }
    });
  }

  if (companyFilterSearch) {
    companyFilterSearch.addEventListener("input", () => updateCompanyDropdown());
  }

  if (companyFilterList) {
    companyFilterList.addEventListener("change", (e) => {
      const cb = e.target.closest(".company-cb");
      if (!cb) return;
      const val = cb.value;
      const selected = new Set(state.filters.companies || []);
      if (cb.checked) selected.add(val);
      else selected.delete(val);
      state.filters.companies = Array.from(selected);
      updateCompanyDropdown();
      fetchJobs(true);
    });
  }

  if (btnClearCompanies) {
    btnClearCompanies.addEventListener("click", () => {
      state.filters.companies = [];
      if (companyFilterSearch) companyFilterSearch.value = "";
      updateCompanyDropdown();
      fetchJobs(true);
    });
  }

  if (ageFilter) {
    ageFilter.addEventListener("change", (e) => {
      state.filters.maxAgeDays = parseInt(e.target.value, 10) || 0;
      fetchJobs(true);
    });
  }

  if (sortFilter) {
    sortFilter.addEventListener("change", (e) => {
      state.filters.sort = e.target.value || "newest";
      fetchJobs(true);
    });
  }

  scoreFilter.addEventListener("input", (e) => {
    const val = e.target.value;
    scoreFilterVal.innerText = `${val}%`;
    state.filters.minScore = parseInt(val, 10);
    fetchJobs(true);
  });

  // ==========================================
  // 4-Tab Career Copilot Drawer
  // ==========================================
  btnCloseDrawer.addEventListener("click", () => assetModal.classList.add("hidden"));
  drawerTabAts.addEventListener("click", () => setActiveDrawerTab("ats"));
  drawerTabCheat.addEventListener("click", () => setActiveDrawerTab("cheat"));
  drawerTabAlumni.addEventListener("click", () => setActiveDrawerTab("alumni"));
  drawerTabResume.addEventListener("click", () => setActiveDrawerTab("resume"));

  function setActiveDrawerTab(tab) {
    [drawerTabAts, drawerTabCheat, drawerTabAlumni, drawerTabResume].forEach(t => {
      t.classList.remove("border-indigo-500", "text-indigo-500");
      t.classList.add("border-transparent", "text-t-muted");
    });
    [drawerContentAts, drawerContentCheat, drawerContentAlumni, drawerContentResume].forEach(c => c.classList.add("hidden"));

    const map = {
      ats: [drawerTabAts, drawerContentAts],
      cheat: [drawerTabCheat, drawerContentCheat],
      alumni: [drawerTabAlumni, drawerContentAlumni],
      resume: [drawerTabResume, drawerContentResume]
    };
    const [tabEl, contentEl] = map[tab];
    tabEl.classList.add("border-indigo-500", "text-indigo-500");
    tabEl.classList.remove("text-t-muted");
    contentEl.classList.remove("hidden");
  }

  window.openAssetDrawer = async function(jobId) {
    const job = state.jobs.find(j => j.job_id === jobId) || state.applications.find(a => a.job_id === jobId);
    if (!job) return;

    document.getElementById("drawerBadge").innerText = job.job_id;
    document.getElementById("drawerTitle").innerText = job.title;
    document.getElementById("drawerCompany").innerText = `${job.company} • ${job.location || "Remote"}`;

    const drawerLinks = [
      "linkOpenCheatSheet", "linkOpenResume",
      "linkRecruiterSearch", "linkHiringManagerSearch",
      "linkAlumniCollege", "linkAlumniCompany"
    ];
    drawerLinks.forEach(id => {
      const el = document.getElementById(id);
      if (el) {
        el.removeAttribute("href");
        el.classList.add("pointer-events-none", "opacity-50");
      }
    });
    document.getElementById("atsMatchedTags").innerHTML = `<span class="text-xs text-t-muted">Analyzing job description keywords...</span>`;
    document.getElementById("atsMissingTags").innerHTML = `<span class="text-xs text-t-muted">Analyzing keyword gaps...</span>`;
    document.getElementById("coverNoteBox").innerText = "⏳ Generating tailored resume, ATS keyword audit, cheat-sheet & referral links...";
    document.getElementById("msgAlum1").innerText = "⏳ Preparing outreach message...";
    document.getElementById("iframeCheatSheet").src = "about:blank";
    document.getElementById("iframeResume").src = "about:blank";

    assetModal.classList.remove("hidden");
    setActiveDrawerTab("ats");

    try {
      const res = await fetch("/api/jobs/generate-assets", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ job_id: jobId })
      });
      const data = await res.json();
      if (!data.success) throw new Error(data.error || "Asset generation failed");

      const matched = (data.ats_analysis && data.ats_analysis.matched_keywords) || [];
      const missing = (data.ats_analysis && data.ats_analysis.suggested_emphasis) || [];

      document.getElementById("atsMatchedTags").innerHTML = matched.length
        ? matched.map(k => `<span class="px-2.5 py-1 rounded-full bg-emerald-500/20 text-emerald-500 font-bold text-[11px]">✓ ${escapeHtml(k.toUpperCase())}</span>`).join("")
        : `<span class="text-xs text-t-muted">Add relevant skills in Profile &amp; Resume to highlight direct matches.</span>`;

      document.getElementById("atsMissingTags").innerHTML = missing.length
        ? missing.map(k => `<span class="px-2.5 py-1 rounded-full bg-amber-500/20 text-amber-500 font-bold text-[11px]">+ ${escapeHtml(k)}</span>`).join("")
        : `<span class="text-xs text-emerald-600 font-semibold">Great coverage — no major keyword gaps detected in this posting!</span>`;

      document.getElementById("coverNoteBox").innerText = data.cover_note || "";

      const setLink = (id, url) => {
        const el = document.getElementById(id);
        if (el && url) {
          el.href = safeUrl(url);
          el.classList.remove("pointer-events-none", "opacity-50");
        }
      };

      setLink("linkOpenCheatSheet", data.cheat_sheet_url);
      document.getElementById("iframeCheatSheet").src = data.cheat_sheet_url;
      setLink("linkOpenResume", data.resume_url);
      document.getElementById("iframeResume").src = data.resume_url;

      if (data.recruiter_links) {
        setLink("linkRecruiterSearch", data.recruiter_links.recruiter_search);
        setLink("linkHiringManagerSearch", data.recruiter_links.hiring_manager_search);
      }
      if (data.alumni_links) {
        setLink("linkAlumniCollege", data.alumni_links.college_alumni_search);
        setLink("linkAlumniCompany", data.alumni_links.company_alumni_search);
        if (data.alumni_links.college_label) {
          document.getElementById("labelAlumniCollege").innerText = `🎓 ${data.alumni_links.college_label} Alumni at ${job.company}`;
        }
        if (data.alumni_links.company_label) {
          document.getElementById("labelAlumniCompany").innerText = `🏢 ${data.alumni_links.company_label} Network at ${job.company}`;
        }
      }
      if (data.outreach_messages) {
        document.getElementById("msgAlum1").innerText = data.outreach_messages.college_alum || "";
      }
      fetchApplications(true);
    } catch (e) {
      document.getElementById("coverNoteBox").innerText = `⚠️ Could not generate assets: ${e.message}`;
      showToast(`Error generating Copilot pack: ${e.message}`, "error");
    }
  };

  window.copyElementText = function(id) {
    const el = document.getElementById(id);
    if (!el) return;
    navigator.clipboard.writeText(el.innerText);
    showToast("Copied to clipboard!", "success");
  };

  // ==========================================
  // Apply, Notes & Settings Modals
  // ==========================================
  window.handleApplyClick = (jobId) => setTimeout(() => openApplyModal(jobId), 350);

  window.openApplyModal = function(jobId) {
    state.pendingApplyJobId = jobId;
    const job = state.jobs.find(j => j.job_id === jobId) || state.applications.find(a => a.job_id === jobId);
    if (job) modalApplyJobInfo.innerText = `${job.company} — ${job.title}`;
    modalApplyNote.value = "Submitted via Direct Career Portal";
    modalApplyConfirm.classList.remove("hidden");
  };

  btnCancelApplyModal.addEventListener("click", () => modalApplyConfirm.classList.add("hidden"));
  btnCancelApplyConfirm.addEventListener("click", () => modalApplyConfirm.classList.add("hidden"));

  btnConfirmApply.addEventListener("click", async () => {
    if (!state.pendingApplyJobId) return;
    try {
      const res = await fetch("/api/jobs/apply", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ job_id: state.pendingApplyJobId, notes: modalApplyNote.value.trim() })
      });
      const data = await res.json();
      if (res.ok && data.success) {
        modalApplyConfirm.classList.add("hidden");
        showToast("Marked Applied & moved to Lifecycle Tracker!", "success");
        fetchStats();
        fetchApplications(true);
      } else {
        showToast(data.error || "Failed to update status", "error");
      }
    } catch (e) {
      showToast("Failed to update status", "error");
    }
  });

  window.openEditAppModal = function(jobId) {
    const app = state.applications.find(a => a.job_id === jobId);
    if (!app) return;
    state.editingAppJobId = jobId;
    document.getElementById("editAppHeader").innerText = `${app.company} — ${app.title}`;
    document.getElementById("editAppInterviewDate").value = app.interview_date || "";
    document.getElementById("editAppNote").value = "";
    document.getElementById("editAppHistory").innerText = app.notes || "No notes yet.";
    modalEditApp.classList.remove("hidden");
  };

  btnCloseEditApp.addEventListener("click", () => modalEditApp.classList.add("hidden"));
  btnCancelEditApp.addEventListener("click", () => modalEditApp.classList.add("hidden"));
  btnSaveEditApp.addEventListener("click", async () => {
    const app = state.applications.find(a => a.job_id === state.editingAppJobId);
    if (!app) return;
    const notes = document.getElementById("editAppNote").value.trim();
    const interview_date = document.getElementById("editAppInterviewDate").value;
    try {
      const res = await fetch("/api/applications/update", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ job_id: app.job_id, status: app.status, notes, interview_date })
      });
      const data = await res.json();
      if (res.ok && data.success) {
        modalEditApp.classList.add("hidden");
        showToast("Notes & interview date saved!", "success");
        fetchApplications(true);
      } else {
        showToast(data.error || "Failed to save updates", "error");
      }
    } catch (e) {
      showToast("Failed to save updates", "error");
    }
  });

  window.updateAppStatus = async function(jobId, newStatus) {
    const app = state.applications.find(a => a.job_id === jobId);
    const prevStatus = app ? app.status : null;
    if (app) {
      app.status = newStatus;
      renderTracker();
    }
    try {
      const res = await fetch("/api/applications/update", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ job_id: jobId, status: newStatus })
      });
      const data = await res.json();
      if (!res.ok || !data.success) throw new Error(data.error || "Update failed");
      showToast(`Status updated to ${newStatus}`, "success");
      fetchStats();
    } catch (e) {
      if (app && prevStatus) {
        app.status = prevStatus;
        renderTracker();
      }
      showToast(`Failed to update status: ${e.message}`, "error");
    }
  };

  window.dismissJob = async function(jobId) {
    const prevJobs = state.jobs;
    state.jobs = state.jobs.filter(j => j.job_id !== jobId);
    renderJobs();
    updateStatsUI();
    try {
      const res = await fetch("/api/jobs/dismiss", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ job_id: jobId })
      });
      const data = await res.json();
      if (!res.ok || !data.success) throw new Error(data.error || "Dismiss failed");
      fetchStats();
      showToast("Listing hidden from feed", "info");
    } catch (e) {
      state.jobs = prevJobs;
      renderJobs();
      updateStatsUI();
      showToast(`Failed to dismiss job: ${e.message}`, "error");
    }
  };

  // Preferences Modal
  btnOpenSettings.addEventListener("click", async () => {
    const data = await loadSettings();
    if (data && data.success) {
      const s = data.settings;
      document.getElementById("setRoles").value = (s.target_roles || []).join(", ");
      document.getElementById("setLocations").value = (s.locations || []).join(", ");
      document.getElementById("setCompanies").value = (s.target_companies || []).join(", ");
      document.getElementById("setCurrency").value = s.salary_currency || "USD";
      document.getElementById("setSalary").value = s.expected_salary || "";
      document.getElementById("setThreshold").value = s.match_score_threshold ?? 60;
      const minExpEl = document.getElementById("setMinExp");
      const maxExpEl = document.getElementById("setMaxExp");
      if (minExpEl) minExpEl.value = s.min_experience_years ?? 0;
      if (maxExpEl) maxExpEl.value = s.max_experience_years ?? 10;
      const workAuthEl = document.getElementById("setWorkAuth");
      if (workAuthEl) workAuthEl.value = s.work_authorization_country || "";
      const exclEl = document.getElementById("setExcludeRestricted");
      if (exclEl) exclEl.checked = s.exclude_restricted_citizenship !== false;
    }
    modalSettings.classList.remove("hidden");
  });

  btnCloseSettings.addEventListener("click", () => modalSettings.classList.add("hidden"));
  btnCancelSettings.addEventListener("click", () => modalSettings.classList.add("hidden"));
  btnSaveSettings.addEventListener("click", async () => {
    const splitCsv = (val) => val.split(",").map(x => x.trim()).filter(Boolean);
    const roles = splitCsv(document.getElementById("setRoles").value);
    if (!roles.length) {
      showToast("Please enter at least one target role.", "error");
      return;
    }
    const minExpEl = document.getElementById("setMinExp");
    const maxExpEl = document.getElementById("setMaxExp");
    const workAuthEl = document.getElementById("setWorkAuth");
    const exclEl = document.getElementById("setExcludeRestricted");
    const payload = {
      target_roles: roles,
      locations: splitCsv(document.getElementById("setLocations").value),
      target_companies: splitCsv(document.getElementById("setCompanies").value),
      salary_currency: document.getElementById("setCurrency").value,
      expected_salary: document.getElementById("setSalary").value,
      match_score_threshold: parseIntOr(document.getElementById("setThreshold").value, 60),
      min_experience_years: minExpEl ? parseNumOr(minExpEl.value, 0) : undefined,
      max_experience_years: maxExpEl ? parseNumOr(maxExpEl.value, 10) : undefined,
      work_authorization_country: workAuthEl ? workAuthEl.value : "",
      exclude_restricted_citizenship: exclEl ? exclEl.checked : true
    };
    try {
      const res = await fetch("/api/settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });
      const data = await res.json();
      if (data.success) {
        modalSettings.classList.add("hidden");
        await loadSettings();
        showToast("Preferences saved! Rescanning live matches...", "success");
        await runLiveScan(true);
      } else {
        showToast(data.error || "Failed to save preferences", "error");
      }
    } catch (e) {
      showToast("Failed to save preferences", "error");
    }
  });

  // Keyboard Shortcut: Cmd/Ctrl + K
  document.addEventListener("keydown", (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key === "k") {
      e.preventDefault();
      searchInput.focus();
    }
  });

  // Toast Helper
  window.showToast = function(msg, type = "info") {
    const container = document.getElementById("toastContainer");
    if (!container) return;
    const toast = document.createElement("div");
    toast.className = "toast-msg";
    const icon = type === "success" ? "✅" : (type === "error" ? "⚠️" : "⚡");
    toast.innerHTML = `<span>${icon}</span><span>${escapeHtml(msg)}</span>`;
    container.appendChild(toast);
    setTimeout(() => {
      toast.style.opacity = "0";
      toast.style.transform = "translateY(10px)";
      toast.style.transition = "all 0.3s ease";
      setTimeout(() => toast.remove(), 300);
    }, 3200);
  };

  // Instant Refresh
  const btnRefreshJobs = document.getElementById("btnRefreshJobs");
  const refreshIcon = document.getElementById("refreshIcon");
  if (btnRefreshJobs) {
    btnRefreshJobs.addEventListener("click", async () => {
      if (refreshIcon) refreshIcon.classList.add("spin-action");
      showToast("Syncing from local vault...", "info");
      await Promise.all([fetchStats(), fetchJobs(true), fetchApplications(true)]);
      setTimeout(() => {
        if (refreshIcon) refreshIcon.classList.remove("spin-action");
        showToast(`Synced! ${state.jobs.length} jobs available`, "success");
      }, 350);
    });
  }

  // Non-blocking in-app update check against GitHub Releases
  async function checkForUpdates() {
    try {
      const res = await fetch("/api/version");
      if (!res.ok) return;
      const info = await res.json();
      if (!info.update_available) return;

      const dismissedVer = localStorage.getItem("dismissedUpdateVersion");
      if (dismissedVer === info.latest_version) return;

      const banner = document.getElementById("updateBanner");
      const title = document.getElementById("updateBannerTitle");
      const sub = document.getElementById("updateBannerSub");
      const btnGit = document.getElementById("btnUpdateGitNow");
      const linkDl = document.getElementById("linkUpdateDownload");
      const linkNotes = document.getElementById("linkUpdateNotes");
      const btnDismiss = document.getElementById("btnDismissUpdate");
      if (!banner) return;

      title.textContent = `Update Available: v${info.latest_version}`;
      sub.textContent = `(You are on v${info.current_version} — your local data stays untouched)`;
      const notesEl = document.getElementById("updateBannerNotes");
      const cleanNotes = String(info.release_notes || "")
        .replace(/[#*_`>]+/g, "")
        .replace(/\s+/g, " ")
        .trim();
      if (notesEl && cleanNotes) {
        notesEl.textContent = `What's new: ${cleanNotes}`;
        notesEl.classList.remove("hidden");
      }
      linkNotes.href = info.release_url;
      const isMac = (info.platform || "").toLowerCase() === "darwin" || navigator.platform.toLowerCase().includes("mac");
      linkDl.href = isMac ? info.dmg_url : info.zip_url;
      linkDl.textContent = isMac ? "⬇️ Download .dmg" : "⬇️ Download .zip";

      if (info.is_git_repo && btnGit) {
        btnGit.classList.remove("hidden");
        btnGit.onclick = async () => {
          btnGit.disabled = true;
          btnGit.textContent = "Updating...";
          try {
            const upRes = await fetch("/api/update/git-pull", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
            const upData = await upRes.json();
            if (upData.success) {
              showToast("Updated! Restarting Career Agent Studio...", "success");
              setTimeout(() => window.location.reload(), 2000);
            } else {
              showToast(upData.error || "Update failed", "error");
              btnGit.disabled = false;
              btnGit.textContent = "⚡ Update & Restart";
            }
          } catch (err) {
            showToast(`Update error: ${err.message}`, "error");
            btnGit.disabled = false;
            btnGit.textContent = "⚡ Update & Restart";
          }
        };
      }

      if (btnDismiss) {
        btnDismiss.onclick = () => {
          localStorage.setItem("dismissedUpdateVersion", info.latest_version);
          banner.classList.add("hidden");
        };
      }
      banner.classList.remove("hidden");
    } catch (_) {
      // Offline or unreachable — stay silent
    }
  }

  // Initial Load: check onboarding status first!
  async function initApp() {
    const settingsRes = await loadSettings();
    const isComplete = settingsRes && settingsRes.onboarding_complete;
    if (!isComplete) {
      setOnboardingStep(1);
      if (btnCloseOnboarding) btnCloseOnboarding.classList.add("hidden");
      modalOnboarding.classList.remove("hidden");
    } else if (btnCloseOnboarding) {
      btnCloseOnboarding.classList.remove("hidden");
    }
    await Promise.all([fetchStats(), fetchJobs(true), fetchApplications(true)]);
    checkForUpdates();
  }

  initApp();
});
