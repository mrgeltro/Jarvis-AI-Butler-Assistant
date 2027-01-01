class RealEstateUI {
  constructor() {
    this.card = null;
    this.sessionId = "default";
    this.currentQuestion = null;
    this.totalQuestions = 8;
    this.answers = {};
    this.jobId = null;
  }

  open(action, data) {
    // Remove existing card if present
    if (this.card) {
      this.card.remove();
    }

    // Clone template
    const template = document.getElementById("re-skill-card-template");
    if (!template) {
      console.error("realestate: skill card template not found");
      return;
    }
    this.card = template.content.cloneNode(true);

    // Set session ID from data if provided
    if (data && data.session_id) {
      this.sessionId = data.session_id;
    }

    // Handle different actions
    const card = this.card;

    switch (action) {
      case "show_question_card":
        this.renderQuestion(card, data.question_flow);
        break;
      case "show_progress":
        this.renderProgress(card, data);
        break;
      case "show_report":
        this.renderReport(card, data);
        break;
      case "show_curriculum":
        this.renderCurriculum(card, data);
        break;
      case "close":
        this.close();
        return;
      case "minimize":
        this.minimize();
        return;
      case "reset":
        this.reset();
        return;
    }

    // Inject into DOM
    document.body.appendChild(this.card);

    // Bind events
    this.bindEvents();

    // Announce opening
    this.announce("Property analysis skill card opened");
  }

  close() {
    if (this.card) {
      this.card.remove();
      this.card = null;
    }
    this.announce("Property analysis skill card closed");
  }

  minimize() {
    if (this.card) {
      this.card.classList.add("minimized");
      this.announce("Property analysis skill card minimized");
    }
  }

  reset() {
    this.answers = {};
    this.currentQuestion = null;
    this.jobId = null;
    if (this.card) {
      this.card.innerHTML = "";
      this.open("show_question_card", {
        question_flow: this.getInitialQuestion()
      });
    }
  }

  getInitialQuestion() {
    return {
      step: 1,
      total: this.totalQuestions,
      question: {
        key: "location",
        text: "What is the property location?",
        type: "text",
        validation: { required: true }
      }
    };
  }

  renderQuestion(card, questionFlow) {
    const skBody = card.querySelector(".sk-body");
    if (!skBody) return;

    const { step, total, question } = questionFlow;

    // Render progress bar
    this.renderProgressBar(skBody, step, total);

    // Render question header
    const skHead = card.querySelector(".sk-head");
    if (skHead) {
      skHead.querySelector(".sk-title").textContent = `PROPERTY ANALYSIS - Step ${step} of ${total}`;
    }

    // Clear body and render question
    skBody.innerHTML = "";

    // Question label
    const label = document.createElement("label");
    label.className = "sk-question-label";
    label.textContent = `Question ${step}:`;
    skBody.appendChild(label);

    // Question text
    const questionDiv = document.createElement("div");
    questionDiv.className = "sk-question-text";
    questionDiv.textContent = question.text;
    skBody.appendChild(questionDiv);

    // Render input based on type
    const inputContainer = document.createElement("div");
    inputContainer.className = "sk-question-input";

    switch (question.type) {
      case "text":
        const textInput = document.createElement("input");
        textInput.type = "text";
        textInput.className = "sk-input";
        textInput.placeholder = question.text;
        textInput.required = question.validation && question.validation.required;
        if (question.key in this.answers) {
          textInput.value = this.answers[question.key];
        }
        inputContainer.appendChild(textInput);
        break;

      case "select":
        const selectInput = document.createElement("select");
        selectInput.className = "sk-input";
        if (question.options) {
          question.options.forEach(opt => {
            const option = document.createElement("option");
            option.value = opt;
            option.textContent = opt;
            selectInput.appendChild(option);
          });
        }
        if (question.key in this.answers) {
          selectInput.value = this.answers[question.key];
        }
        inputContainer.appendChild(selectInput);
        break;

      case "number":
        const numberInput = document.createElement("input");
        numberInput.type = "number";
        numberInput.className = "sk-input";
        numberInput.placeholder = question.text;
        numberInput.required = question.validation && question.validation.required;
        if (question.key in this.answers) {
          numberInput.value = this.answers[question.key];
        }
        inputContainer.appendChild(numberInput);
        break;

      case "multi_select":
        if (question.options) {
          question.options.forEach(opt => {
            const container = document.createElement("div");
            container.className = "sk-checkbox";
            const checkbox = document.createElement("input");
            checkbox.type = "checkbox";
            checkbox.value = opt;
            checkbox.className = "sk-checkbox-input";
            if (this.answers[question.key] && this.answers[question.key].includes(opt)) {
              checkbox.checked = true;
            }
            container.appendChild(checkbox);
            const label = document.createElement("label");
            label.textContent = opt;
            container.appendChild(label);
            inputContainer.appendChild(container);
          });
        }
        break;
    }

    skBody.appendChild(inputContainer);

    // Navigation buttons
    const navDiv = document.createElement("div");
    navDiv.className = "sk-nav-buttons";

    const prevBtn = document.createElement("button");
    prevBtn.className = "sk-nav-btn sk-prev";
    prevBtn.textContent = "Previous";
    prevBtn.disabled = step <= 1;
    prevBtn.addEventListener("click", () => this.navigate("prev"));

    const nextBtn = document.createElement("button");
    nextBtn.className = "sk-nav-btn sk-next";
    nextBtn.textContent = step === total ? "Finish" : "Next";
    nextBtn.addEventListener("click", () => this.submitAnswer(question, nextBtn));

    navDiv.appendChild(prevBtn);
    navDiv.appendChild(nextBtn);
    skBody.appendChild(navDiv);
  }

  renderProgressBar(container, step, total) {
    // Check if progress already exists
    if (container.querySelector(".sk-progress-bar")) return;

    const progressDiv = document.createElement("div");
    progressDiv.className = "sk-progress-bar";
    progressDiv.innerHTML = `
      <div class="sk-progress-label">Progress</div>
      <div class="sk-progress-fill" style="width: ${((step - 1) / total) * 100}%"></div>
      <span class="sk-progress-text">Step ${step} of ${total}</span>
    `;
    container.insertBefore(progressDiv, container.firstChild);
  }

  renderProgress(card, data) {
    const skBody = card.querySelector(".sk-body");
    if (!skBody) return;

    skBody.innerHTML = "";

    // Progress header
    const header = document.createElement("div");
    header.className = "sk-progress-header";
    header.innerHTML = `
      <span class="sk-progress-title">Analysis Progress</span>
      <span class="sk-progress-percent">${data.progress || 0}%</span>
    `;
    skBody.appendChild(header);

    // Steps overview
    const stepsDiv = document.createElement("div");
    stepsDiv.className = "sk-steps-overview";

    const steps = ["Location", "Property Type", "Size (m²)", "Floor", "Price", "Condition", "Furnished", "Strategy"];
    const stepStatuses = data.answers || {};

    steps.forEach((stepName, i) => {
      const stepEl = document.createElement("div");
      stepEl.className = `sk-step-item ${stepStatuses[i] ? "completed" : ""}`;
      stepEl.innerHTML = `
        <span class="sk-step-number">${i + 1}</span>
        <span class="sk-step-name">${stepName}</span>
      `;
      stepsDiv.appendChild(stepEl);
    });

    skBody.appendChild(stepsDiv);

    // Status and controls
    const controlsDiv = document.createElement("div");
    controlsDiv.className = "sk-progress-controls";

    if (data.status === "complete") {
      const finishBtn = document.createElement("button");
      finishBtn.className = "sk-btn sk-primary";
      finishBtn.textContent = "View Results";
      finishBtn.addEventListener("click", () => this.close());
      controlsDiv.appendChild(finishBtn);
    } else {
      const resumeBtn = document.createElement("button");
      resumeBtn.className = "sk-btn sk-secondary";
      resumeBtn.textContent = "Resume Analysis";
      resumeBtn.addEventListener("click", () => this.close());
      controlsDiv.appendChild(resumeBtn);

      if (data.job_id) {
        this.jobId = data.job_id;
      }
    }

    skBody.appendChild(controlsDiv);
  }

  renderReport(card, data) {
    const skBody = card.querySelector(".sk-body");
    if (!skBody) return;

    skBody.innerHTML = "";

    const profile = data.profile || {};
    const scores = data.scores || {};

    // Report header
    const header = document.createElement("div");
    header.className = "sk-report-header";
    header.innerHTML = `
      <h3 class="sk-report-title">Analysis Complete</h3>
      <p class="sk-report-subtitle">Property: ${profile.location || "Unknown"}</p>
    `;
    skBody.appendChild(header);

    // Score summary
    const scoreDiv = document.createElement("div");
    scoreDiv.className = "sk-score-summary";
    const composite = scores.composite || 0;
    scoreDiv.innerHTML = `
      <div class="sk-score-value">${composite}/100</div>
      <div class="sk-score-label">${scores.recommendation || "Review needed"}</div>
    `;
    skBody.appendChild(scoreDiv);

    // Detail cards for each strategy
    const detailsDiv = document.createElement("div");
    detailsDiv.className = "sk-report-details";

    const strategyNames = {
      flip: "Fix & Flip",
      rental: "Rental",
      brrrr: "BRRRR",
      screen: "Screening"
    };

    // Create a card for each available strategy
    let hasContent = false;

    if (scores.flip !== undefined) {
      hasContent = true;
      const flipCard = document.createElement("div");
      flipCard.className = "sk-report-detail-card";
      flipCard.innerHTML = `
        <h4 class="sk-detail-title">${strategyNames.flip}</h4>
        <p class="sk-detail-text">Score: ${scores.flip}/100</p>
        <p class="sk-detail-text">Max Offer: $${scores.max_pay || "N/A"}</p>
        <p class="sk-detail-text">70% Rule: ${scores.seventy_percent_rule ? "Passes" : "Fails"}</p>
      `;
      detailsDiv.appendChild(flipCard);
    }

    if (scores.rental !== undefined) {
      hasContent = true;
      const rentalCard = document.createElement("div");
      rentalCard.className = "sk-report-detail-card";
      rentalCard.innerHTML = `
        <h4 class="sk-detail-title">${strategyNames.rental}</h4>
        <p class="sk-detail-text">Score: ${scores.rental}/100</p>
        <p class="sk-detail-text">Cash-on-Cash: ${scores.cash_on_cash || "N/A"}%</p>
        <p class="sk-detail-text">Cap Rate: ${scores.cap_rate || "N/A"}%</p>
      `;
      detailsDiv.appendChild(rentalCard);
    }

    if (scores.brrrr !== undefined) {
      hasContent = true;
      const brrrrCard = document.createElement("div");
      brrrrCard.className = "sk-report-detail-card";
      brrrrCard.innerHTML = `
        <h4 class="sk-detail-title">${strategyNames.brrrr}</h4>
        <p class="sk-detail-text">Score: ${scores.brrrr}/100</p>
        <p class="sk-detail-text">Refi Recovery: ${scores.refi_recovery_pct || "N/A"}%</p>
        <p class="sk-detail-text">Velocity: ${scores.velocity_months || "N/A"} months</p>
      `;
      detailsDiv.appendChild(brrrrCard);
    }

    if (scores.screen !== undefined) {
      hasContent = true;
      const screenCard = document.createElement("div");
      screenCard.className = "sk-report-detail-card";
      screenCard.innerHTML = `
        <h4 class="sk-detail-title">Screening</h4>
        <p class="sk-detail-text">Score: ${scores.screen}/100</p>
        <p class="sk-detail-text">${scores.details || "Quick analysis complete"}</p>
      `;
      detailsDiv.appendChild(screenCard);
    }

    skBody.appendChild(detailsDiv);

    // Controls
    const controlsDiv = document.createElement("div");
    controlsDiv.className = "sk-report-controls";

    const newAnalysisBtn = document.createElement("button");
    newAnalysisBtn.className = "sk-btn sk-primary";
    newAnalysisBtn.textContent = "New Analysis";
    newAnalysisBtn.addEventListener("click", () => this.reset());

    const closeBtn = document.createElement("button");
    closeBtn.className = "sk-btn sk-secondary";
    closeBtn.textContent = "Close";
    closeBtn.addEventListener("click", () => this.close());

    controlsDiv.appendChild(newAnalysisBtn);
    controlsDiv.appendChild(closeBtn);
    skBody.appendChild(controlsDiv);
  }

  renderCurriculum(card, data) {
    const skBody = card.querySelector(".sk-body");
    if (!skBody) return;

    skBody.innerHTML = "";

    const lesson = data.lesson || data.topic;
    const title = data.title || (lesson ? lesson.title : "Real Estate Curriculum");

    // Header
    const header = document.createElement("div");
    header.className = "sk-curriculum-header";
    header.innerHTML = `
      <h3 class="sk-curriculum-title">${title}</h3>
      <button class="sk-btn sk-close-curriculum" aria-label="Close curriculum">×</button>
    `;
    skBody.appendChild(header);

    if (!lesson) {
      skBody.innerHTML += "<p>No lesson content available.</p>";
      return;
    }

    // Content
    const contentDiv = document.createElement("div");
    contentDiv.className = "sk-curriculum-content";

    if (lesson.content) {
      contentDiv.innerHTML = `<p>${lesson.content}</p>`;
    }

    if (lesson.formula) {
      const formulaDiv = document.createElement("div");
      formulaDiv.className = "sk-curriculum-formula";
      formulaDiv.innerHTML = `<strong>Formula:</strong> ${lesson.formula}`;
      contentDiv.appendChild(formulaDiv);
    }

    if (lesson.steps && lesson.steps.length > 0) {
      const stepsDiv = document.createElement("div");
      stepsDiv.className = "sk-curriculum-steps";
      lesson.steps.forEach((step, i) => {
        const stepEl = document.createElement("div");
        stepEl.className = "sk-curriculum-step";
        stepEl.innerHTML = `<span class="sk-step-number">${i + 1}.</span> ${step}`;
        stepsDiv.appendChild(stepEl);
      });
      contentDiv.appendChild(stepsDiv);
    }

    if (lesson.topics && lesson.topics.length > 0) {
      const topicsDiv = document.createElement("div");
      topicsDiv.className = "sk-curriculum-topics";
      lesson.topics.forEach(topic => {
        const topicEl = document.createElement("div");
        topicEl.className = "sk-curriculum-topic";
        topicEl.textContent = topic;
        topicsDiv.appendChild(topicEl);
      });
      contentDiv.appendChild(topicsDiv);
    }

    skBody.appendChild(contentDiv);

    // Controls
    const controlsDiv = document.createElement("div");
    controlsDiv.className = "sk-curriculum-controls";

    const closeBtn = document.createElement("button");
    closeBtn.className = "sk-btn";
    closeBtn.textContent = "Close";
    closeBtn.addEventListener("click", () => this.close());

    controlsDiv.appendChild(closeBtn);
    skBody.appendChild(controlsDiv);
  }

  bindEvents() {
    if (!this.card) return;

    const card = this.card;

    // Close button
    const closeBtn = card.querySelector("[data-close]");
    if (closeBtn) {
      closeBtn.addEventListener("click", () => this.close());
    }

    // Collapse button
    const collapseBtn = card.querySelector("[data-collapse]");
    if (collapseBtn) {
      collapseBtn.addEventListener("click", () => this.minimize());
    }

    // Input form submission
    const form = card.querySelector("form");
    if (form) {
      form.addEventListener("submit", (e) => {
        e.preventDefault();
        const input = card.querySelector(".sk-input");
        if (input) {
          const answer = input.value.trim();
          const questionKey = input.name || "location";
          this.answers[questionKey] = answer;

          // Find current question flow data
          const step = parseInt(card.querySelector(".sk-progress-text")?.textContent || "1");
          this.submitAnswer({}, {}, step);
        }
      });
    }

    // Navigation buttons
    const prevBtn = card.querySelector(".sk-prev");
    if (prevBtn) {
      prevBtn.addEventListener("click", () => this.navigate("prev"));
    }

    const nextBtn = card.querySelector(".sk-next");
    if (nextBtn) {
      nextBtn.addEventListener("click", () => this.submitNext());
    }

    // Close curriculum button
    const closeCurriculumBtn = card.querySelector(".sk-close-curriculum");
    if (closeCurriculumBtn) {
      closeCurriculumBtn.addEventListener("click", () => this.close());
    }
  }

  navigate(direction) {
    if (direction === "prev") {
      if (this.currentQuestion && this.currentQuestion.step > 1) {
        this.currentQuestion.step--;
        this.renderQuestion(this.card, {
          step: this.currentQuestion.step,
          total: this.totalQuestions,
          question: this.currentQuestion
        });
      }
    } else {
      this.submitNext();
    }
  }

  submitNext() {
    // Collect answer from current input
    const input = this.card?.querySelector(".sk-input");
    if (input) {
      const answer = input.value.trim();
      const questionKey = input.name || "location";
      if (answer) {
        this.answers[questionKey] = answer;
      }
    }

    // Determine next step
    const currentStep = this.currentQuestion ? this.currentQuestion.step : 1;
    const nextStep = currentStep + 1;

    if (nextStep > this.totalQuestions) {
      // Flow complete - would trigger analysis
      this.announce("Property analysis complete. Preparing report...");
      return;
    }

    // Render next question - this would need question flow data
    // For now, advance to next step
    this.currentQuestion = { step: nextStep, total: this.totalQuestions, question: { key: "", text: "", type: "text" } };
    this.renderQuestion(this.card, {
      step: nextStep,
      total: this.totalQuestions,
      question: this.currentQuestion
    });
  }

  submitAnswer(question, nextBtn, step) {
    // Collect answer from current input
    const input = this.card?.querySelector(".sk-input");
    if (input) {
      const answer = input.value.trim();
      if (answer && question.key) {
        this.answers[question.key] = answer;
      }
    }

    // In real implementation, this would send to /chat
    // For now, advance to next step
    const nextStep = (step || 1) + 1;

    if (nextStep > this.totalQuestions) {
      this.announce("Analysis complete. Processing results...");
      return;
    }

    this.currentQuestion = { step: nextStep, total: this.totalQuestions, question: { key: "", text: "", type: "text" } };
    this.renderQuestion(this.card, {
      step: nextStep,
      total: this.totalQuestions,
      question: this.currentQuestion
    });
  }

  announce(message) {
    // Use existing TTS if available
    if (window.S && window.S.speak) {
      window.S.speak(message);
    } else {
      console.log("[realestate UI]", message);
    }
  }
}

// Initialize when DOM is ready
document.addEventListener("DOMContentLoaded", () => {
  window.realestateUI = new RealEstateUI();

  // Listen for skill card API messages from the backend
  window.addEventListener("message", (e) => {
    if (e.data && e.data.skill === "realestate") {
      const { action, data } = e.data;
      if (action && window.realestateUI[action]) {
        window.realestateUI[action](data);
      }
    }
  });
});