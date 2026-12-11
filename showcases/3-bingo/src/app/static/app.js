// Implements: REQ-9, REQ-10, REQ-15, REQ-16, REQ-17, REQ-25, CLS-GameService
/*
 * Lecture Bingo: mobile web app (HTML + JavaScript, runs in the phone browser
 * without installation, shows the 5x5 card without horizontal scrolling).
 *
 * Marking rules (REQ-9, REQ-10, REQ-25):
 *  - tapping a square marks its word on the server;
 *  - tapping an ALREADY marked square leaves it marked and sends nothing, so a
 *    bingo can never be lost by tapping the same word twice (idempotent mark);
 *  - a mark is removed only through the explicit "Unmark mode" action, which
 *    is the only place that sends an unmark request.
 *
 * The app polls the game service once per second and renders card, own marks,
 * status, winner and leaderboard from that single JSON payload (REQ-15, REQ-16).
 */
(function () {
  "use strict";

  var POLL_MS = 1000;
  var STORAGE_KEY = "lectureBingo.session.v1";
  var SQUARES = 25;

  var state = {
    joinCode: "",
    nickname: "",
    hostToken: "",
    card: [],
    marks: Object.create(null),
    pendingMarks: Object.create(null),
    pendingUnmarks: Object.create(null),
    status: "",
    winner: null,
    leaderboard: [],
    unmarkMode: false,
    pollTimer: null
  };

  var ui = {};
  var messageTimer = null;

  // -----------------------------------------------------------------
  // Pure marking rules (no DOM, easy to unit test)
  // -----------------------------------------------------------------

  function isMarked(marks, word) {
    if (word === null || word === undefined || word === "") {
      return false;
    }
    return !!marks && marks[word] === true;
  }

  function marksFromList(words) {
    var marks = Object.create(null);
    (words || []).forEach(function (word) {
      if (typeof word === "string" && word !== "") {
        marks[word] = true;
      }
    });
    return marks;
  }

  /*
   * Apply one tap to a session-like object {card, marks, unmarkMode} and return
   * {action: "mark" | "unmark" | "none", word: string|null}.
   *
   * A tap on a marked square is a no-op: it never unmarks (REQ-9, REQ-10).
   * Only in explicit unmark mode may a tap remove a mark (REQ-25).
   */
  function tapSquare(session, index) {
    if (!session.marks) {
      session.marks = Object.create(null);
    }
    var card = session.card || [];
    var word = card[index];
    if (word === null || word === undefined || word === "") {
      return { action: "none", word: null }; // free centre field
    }
    var marked = isMarked(session.marks, word);
    if (session.unmarkMode) {
      if (!marked) {
        return { action: "none", word: word };
      }
      delete session.marks[word];
      return { action: "unmark", word: word };
    }
    if (marked) {
      // Already marked: keep the mark, send nothing, never toggle it off.
      return { action: "none", word: word };
    }
    session.marks[word] = true;
    return { action: "mark", word: word };
  }

  // Expose the pure helpers (handy for tests, harmless in the browser).
  var exported = { tapSquare: tapSquare, isMarked: isMarked, marksFromList: marksFromList };
  if (typeof window !== "undefined") {
    window.LectureBingo = exported;
  }
  if (typeof module !== "undefined" && module.exports) {
    module.exports = exported;
  }

  // -----------------------------------------------------------------
  // Boot
  // -----------------------------------------------------------------

  if (typeof document !== "undefined") {
    document.addEventListener("DOMContentLoaded", start);
  }

  function byId(id) {
    return document.getElementById(id);
  }

  function start() {
    ui.startView = byId("view-start");
    ui.gameView = byId("view-game");
    ui.joinCodeInput = byId("join-code");
    ui.nicknameInput = byId("nickname");
    ui.joinButton = byId("join-button");
    ui.startError = byId("start-error");
    ui.topicSelect = byId("topic-select");
    ui.createButton = byId("create-button");
    ui.hostResult = byId("host-result");
    ui.hostJoinCode = byId("host-join-code");
    ui.hostToken = byId("host-token");
    ui.closeGameButton = byId("close-game-button");
    ui.hostMessage = byId("host-message");
    ui.gameCode = byId("game-code");
    ui.gameStatus = byId("game-status");
    ui.gameMessage = byId("game-message");
    ui.winnerBanner = byId("winner-banner");
    ui.card = byId("card");
    ui.unmarkToggle = byId("unmark-toggle");
    ui.leaveButton = byId("leave-button");
    ui.leaderboard = byId("leaderboard");

    buildBoard();

    ui.joinButton.addEventListener("click", onJoin);
    ui.joinCodeInput.addEventListener("keydown", onEnter(onJoin));
    ui.nicknameInput.addEventListener("keydown", onEnter(onJoin));
    ui.createButton.addEventListener("click", onCreate);
    ui.closeGameButton.addEventListener("click", onClose);
    ui.unmarkToggle.addEventListener("click", onToggleUnmarkMode);
    ui.leaveButton.addEventListener("click", onLeave);

    loadTopics();
    restoreSession();
  }

  function onEnter(handler) {
    return function (event) {
      if (event.key === "Enter") {
        event.preventDefault();
        handler();
      }
    };
  }

  // -----------------------------------------------------------------
  // HTTP helpers
  // -----------------------------------------------------------------

  function api(method, path, body) {
    var options = { method: method, headers: {} };
    if (body !== undefined && body !== null) {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body);
    }
    return fetch(path, options).then(function (response) {
      return response.text().then(function (text) {
        var data = {};
        if (text) {
          try {
            data = JSON.parse(text);
          } catch (error) {
            data = {};
          }
        }
        if (!response.ok) {
          throw new Error((data && data.error) || "Request failed (" + response.status + ").");
        }
        return data;
      });
    });
  }

  function gamePath(suffix) {
    return "/api/games/" + encodeURIComponent(state.joinCode) + suffix;
  }

  // -----------------------------------------------------------------
  // Host actions
  // -----------------------------------------------------------------

  function loadTopics() {
    api("GET", "/api/topics").then(function (data) {
      var topics = (data && data.topics) || [];
      ui.topicSelect.innerHTML = "";
      if (!topics.length) {
        var empty = document.createElement("option");
        empty.value = "";
        empty.textContent = "No topics available";
        ui.topicSelect.appendChild(empty);
        ui.createButton.disabled = true;
        return;
      }
      topics.forEach(function (topic) {
        var option = document.createElement("option");
        option.value = topic.id;
        option.textContent = topic.name + " (" + topic.word_count + " words)";
        ui.topicSelect.appendChild(option);
      });
    }).catch(function (error) {
      showHostMessage(error.message);
    });
  }

  function onCreate() {
    var topicId = ui.topicSelect.value;
    if (!topicId) {
      showHostMessage("Please choose a topic.");
      return;
    }
    api("POST", "/api/games", { topic_id: topicId }).then(function (data) {
      state.hostToken = data.host_token || "";
      ui.hostJoinCode.textContent = data.join_code || "";
      ui.hostToken.textContent = data.host_token || "";
      ui.hostResult.hidden = false;
      ui.joinCodeInput.value = data.join_code || "";
      showHostMessage("");
    }).catch(function (error) {
      showHostMessage(error.message);
    });
  }

  function onClose() {
    var code = ui.hostJoinCode.textContent || "";
    if (!code) {
      return;
    }
    api("POST", "/api/games/" + encodeURIComponent(code) + "/close", {
      host_token: state.hostToken
    }).then(function () {
      showHostMessage("Game closed.");
    }).catch(function (error) {
      showHostMessage(error.message);
    });
  }

  function showHostMessage(message) {
    ui.hostMessage.textContent = message || "";
    ui.hostMessage.hidden = !message;
  }

  // -----------------------------------------------------------------
  // Player: join, poll, mark
  // -----------------------------------------------------------------

  function onJoin() {
    var code = trim(ui.joinCodeInput.value).toUpperCase();
    var nickname = trim(ui.nicknameInput.value);
    if (!code) {
      showStartError("Please enter the join code.");
      return;
    }
    if (!nickname) {
      showStartError("Please enter a nickname.");
      return;
    }
    showStartError("");
    api("POST", "/api/games/" + encodeURIComponent(code) + "/join", {
      nickname: nickname
    }).then(function (data) {
      state.joinCode = data.join_code || code;
      state.nickname = data.nickname || nickname;
      state.unmarkMode = false;
      ui.joinCodeInput.value = state.joinCode;
      ui.nicknameInput.value = state.nickname;
      saveSession();
      showGameView();
      applyState(data);
      startPolling();
    }).catch(function (error) {
      showStartError(error.message);
    });
  }

  function refreshState() {
    if (!state.joinCode || !state.nickname) {
      return;
    }
    api("GET", gamePath("/state") + "?nickname=" + encodeURIComponent(state.nickname))
      .then(applyState)
      .catch(function (error) {
        showGameMessage(error.message);
      });
  }

  function startPolling() {
    stopPolling();
    state.pollTimer = setInterval(refreshState, POLL_MS);
  }

  function stopPolling() {
    if (state.pollTimer) {
      clearInterval(state.pollTimer);
      state.pollTimer = null;
    }
  }

  function sendMark(word) {
    state.pendingMarks[word] = true;
    api("POST", gamePath("/mark"), { nickname: state.nickname, word: word })
      .then(function (data) {
        delete state.pendingMarks[word];
        applyState(data);
      })
      .catch(function (error) {
        delete state.pendingMarks[word];
        showGameMessage(error.message);
        refreshState();
      });
  }

  function sendUnmark(word) {
    state.pendingUnmarks[word] = true;
    api("POST", gamePath("/unmark"), { nickname: state.nickname, word: word })
      .then(function (data) {
        delete state.pendingUnmarks[word];
        applyState(data);
      })
      .catch(function (error) {
        delete state.pendingUnmarks[word];
        showGameMessage(error.message);
        refreshState();
      });
  }

  function onSquareClick(event) {
    if (!state.joinCode || !state.nickname || !isRunning()) {
      return;
    }
    var index = Number(event.currentTarget.getAttribute("data-index"));
    var outcome = tapSquare(state, index);
    if (outcome.action === "mark") {
      renderBoard();
      sendMark(outcome.word);
    } else if (outcome.action === "unmark") {
      renderBoard();
      sendUnmark(outcome.word);
    }
    // outcome.action === "none": the square keeps its current state. Tapping a
    // marked square never removes the mark and never sends a request (REQ-9).
  }

  function onToggleUnmarkMode() {
    if (!isRunning()) {
      return;
    }
    state.unmarkMode = !state.unmarkMode;
    render();
  }

  function onLeave() {
    stopPolling();
    state.joinCode = "";
    state.nickname = "";
    state.card = [];
    state.marks = Object.create(null);
    state.pendingMarks = Object.create(null);
    state.pendingUnmarks = Object.create(null);
    state.status = "";
    state.winner = null;
    state.leaderboard = [];
    state.unmarkMode = false;
    clearSaved();
    ui.nicknameInput.value = "";
    showStartView();
  }

  // -----------------------------------------------------------------
  // State -> UI
  // -----------------------------------------------------------------

  function applyState(data) {
    data = data || {};
    if (Array.isArray(data.card)) {
      state.card = data.card.slice(0, SQUARES);
    }
    var marks = marksFromList(data.marks);
    Object.keys(state.pendingMarks).forEach(function (word) {
      marks[word] = true;
    });
    Object.keys(state.pendingUnmarks).forEach(function (word) {
      delete marks[word];
    });
    state.marks = marks;
    if (typeof data.status === "string") {
      state.status = data.status;
    }
    state.winner = data.winner || null;
    state.leaderboard = Array.isArray(data.leaderboard) ? data.leaderboard.slice() : [];
    if (typeof data.join_code === "string" && data.join_code) {
      state.joinCode = data.join_code;
    }
    if (typeof data.nickname === "string" && data.nickname) {
      state.nickname = data.nickname;
    }
    render();
  }

  function render() {
    renderBoard();
    ui.gameCode.textContent = state.joinCode;
    ui.gameStatus.textContent = statusLabel(state.status);
    ui.gameStatus.className = "pill status-" + (state.status || "unknown");
    if (state.winner) {
      ui.winnerBanner.textContent = "Bingo! " + state.winner + " wins this round.";
      ui.winnerBanner.hidden = false;
    } else {
      ui.winnerBanner.hidden = true;
    }
    ui.unmarkToggle.textContent = "Unmark mode: " + (state.unmarkMode ? "on" : "off");
    ui.unmarkToggle.setAttribute("aria-pressed", state.unmarkMode ? "true" : "false");
    ui.unmarkToggle.className = state.unmarkMode ? "active" : "";
    ui.unmarkToggle.disabled = !isRunning();
    renderLeaderboard();
  }

  function buildBoard() {
    ui.card.innerHTML = "";
    for (var index = 0; index < SQUARES; index += 1) {
      var cell = document.createElement("button");
      cell.type = "button";
      cell.className = "square";
      cell.setAttribute("data-index", String(index));
      cell.setAttribute("role", "gridcell");
      cell.addEventListener("click", onSquareClick);
      ui.card.appendChild(cell);
    }
  }

  function renderBoard() {
    var cells = ui.card.children;
    var running = isRunning();
    for (var index = 0; index < cells.length; index += 1) {
      var cell = cells[index];
      var word = state.card[index];
      var free = word === null || word === undefined || word === "";
      var marked = !free && isMarked(state.marks, word);
      cell.textContent = free ? "FREE" : word;
      cell.className = "square" + (free ? " free" : "") + (marked ? " marked" : "");
      cell.disabled = free || !running;
      cell.setAttribute("aria-pressed", marked ? "true" : "false");
      cell.setAttribute(
        "aria-label",
        (free ? "Free centre" : word) + (marked ? ", marked" : "")
      );
    }
  }

  function renderLeaderboard() {
    ui.leaderboard.innerHTML = "";
    if (!state.leaderboard.length) {
      var empty = document.createElement("li");
      empty.className = "empty";
      empty.textContent = "No bingo yet.";
      ui.leaderboard.appendChild(empty);
      return;
    }
    state.leaderboard.forEach(function (nickname, position) {
      var item = document.createElement("li");
      item.textContent = (position + 1) + ". " + nickname;
      ui.leaderboard.appendChild(item);
    });
  }

  function isRunning() {
    return state.status === "running";
  }

  function statusLabel(status) {
    if (status === "running") {
      return "Round running";
    }
    if (status === "finished") {
      return "Round finished";
    }
    if (status === "closed") {
      return "Game closed";
    }
    return "Waiting";
  }

  function showGameView() {
    ui.startView.hidden = true;
    ui.gameView.hidden = false;
  }

  function showStartView() {
    ui.gameView.hidden = true;
    ui.startView.hidden = false;
  }

  function showStartError(message) {
    ui.startError.textContent = message || "";
    ui.startError.hidden = !message;
  }

  function showGameMessage(message) {
    ui.gameMessage.textContent = message || "";
    ui.gameMessage.hidden = !message;
    if (messageTimer) {
      clearTimeout(messageTimer);
      messageTimer = null;
    }
    if (message) {
      messageTimer = setTimeout(function () {
        ui.gameMessage.hidden = true;
        messageTimer = null;
      }, 4000);
    }
  }

  // -----------------------------------------------------------------
  // Session memory (REQ-24: reload with the same code and nickname)
  // -----------------------------------------------------------------

  function saveSession() {
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify({
        join_code: state.joinCode,
        nickname: state.nickname,
        host_token: state.hostToken
      }));
    } catch (error) {
      /* private mode: no persistence, the player can type the code again */
    }
  }

  function loadSaved() {
    try {
      var raw = window.localStorage.getItem(STORAGE_KEY);
      return raw ? JSON.parse(raw) : null;
    } catch (error) {
      return null;
    }
  }

  function clearSaved() {
    try {
      window.localStorage.removeItem(STORAGE_KEY);
    } catch (error) {
      /* ignore */
    }
  }

  function restoreSession() {
    var saved = loadSaved();
    if (!saved) {
      return;
    }
    if (saved.host_token) {
      state.hostToken = saved.host_token;
    }
    if (saved.join_code) {
      ui.joinCodeInput.value = saved.join_code;
    }
    if (saved.nickname) {
      ui.nicknameInput.value = saved.nickname;
    }
    if (saved.join_code && saved.nickname) {
      rejoin(saved.join_code, saved.nickname);
    }
  }

  function rejoin(code, nickname) {
    api("POST", "/api/games/" + encodeURIComponent(code) + "/join", {
      nickname: nickname
    }).then(function (data) {
      state.joinCode = data.join_code || code;
      state.nickname = data.nickname || nickname;
      showGameView();
      applyState(data);
      startPolling();
    }).catch(function () {
      // Unknown, closed or finished game: stay on the start screen.
      showStartView();
    });
  }

  function trim(value) {
    return String(value || "").replace(/^\s+|\s+$/g, "");
  }
})();
