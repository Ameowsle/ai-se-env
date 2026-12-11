// Implements: REQ-6, REQ-7, REQ-15, REQ-16, REQ-17, REQ-20, REQ-22, REQ-30, REQ-31
(function () {
  "use strict";

  var state = {
    flatmates: [],
    currentUserId: null,
    activeView: "expenses"
  };

  function byId(id) {
    return document.getElementById(id);
  }

  function todayIso() {
    var now = new Date();
    var month = String(now.getMonth() + 1).padStart(2, "0");
    var day = String(now.getDate()).padStart(2, "0");
    return now.getFullYear() + "-" + month + "-" + day;
  }

  function parseChfToRappen(text) {
    var cleaned = String(text === null || text === undefined ? "" : text).trim().replace(",", ".");
    if (!/^\d+(\.\d{1,2})?$/.test(cleaned)) {
      return null;
    }
    var parts = cleaned.split(".");
    var whole = parseInt(parts[0], 10);
    var fraction = parts.length > 1 ? (parts[1] + "00").slice(0, 2) : "00";
    return whole * 100 + parseInt(fraction, 10);
  }

  function formatChf(rappen) {
    var value = Number(rappen) || 0;
    var negative = value < 0;
    var abs = Math.abs(value);
    return (negative ? "-" : "") + "CHF " + Math.floor(abs / 100) + "." + String(abs % 100).padStart(2, "0");
  }

  function api(path, options) {
    return fetch(path, options || {}).then(function (response) {
      if (response.status === 204) {
        return null;
      }
      return response.text().then(function (text) {
        var payload = null;
        if (text) {
          try {
            payload = JSON.parse(text);
          } catch (error) {
            payload = null;
          }
        }
        if (!response.ok) {
          var message = payload && payload.error ? payload.error : "Request failed (" + response.status + ")";
          throw new Error(message);
        }
        return payload;
      });
    });
  }

  function flatmateName(flatmateId) {
    for (var index = 0; index < state.flatmates.length; index += 1) {
      if (state.flatmates[index].id === flatmateId) {
        return state.flatmates[index].name;
      }
    }
    return "Unknown";
  }

  function emptyMessage(text) {
    var item = document.createElement("li");
    item.className = "empty";
    item.textContent = text;
    return item;
  }

  // --- flatmate roster ---------------------------------------------------

  function renderFlatmates() {
    var currentUser = byId("current-user");
    currentUser.innerHTML = "";
    var placeholder = document.createElement("option");
    placeholder.value = "";
    placeholder.textContent = "Select your name";
    currentUser.appendChild(placeholder);

    var payer = byId("payer");
    payer.innerHTML = "";

    var sharers = byId("sharers");
    sharers.innerHTML = "";

    state.flatmates.forEach(function (flatmate) {
      var option = document.createElement("option");
      option.value = String(flatmate.id);
      option.textContent = flatmate.name;
      currentUser.appendChild(option);

      var payerOption = document.createElement("option");
      payerOption.value = String(flatmate.id);
      payerOption.textContent = flatmate.name;
      payer.appendChild(payerOption);

      var label = document.createElement("label");
      label.className = "sharer";
      var checkbox = document.createElement("input");
      checkbox.type = "checkbox";
      checkbox.value = String(flatmate.id);
      checkbox.checked = true;
      label.appendChild(checkbox);
      label.appendChild(document.createTextNode(" " + flatmate.name));
      sharers.appendChild(label);
    });

    if (state.currentUserId !== null) {
      currentUser.value = String(state.currentUserId);
      payer.value = String(state.currentUserId);
    }
  }

  function handleCurrentUserChange() {
    var value = byId("current-user").value;
    state.currentUserId = value ? Number(value) : null;
    if (state.currentUserId !== null) {
      byId("payer").value = String(state.currentUserId);
    }
  }

  // --- expense list ------------------------------------------------------

  function renderExpenses(expenses) {
    var list = byId("expense-list");
    list.innerHTML = "";
    if (!expenses || !expenses.length) {
      list.appendChild(emptyMessage("No expenses yet."));
      return;
    }
    expenses.forEach(function (expense) {
      var item = document.createElement("li");
      item.className = "expense";

      var header = document.createElement("div");
      header.className = "expense-header";
      var title = document.createElement("span");
      title.className = "expense-title";
      title.textContent = expense.description;
      var amount = document.createElement("span");
      amount.className = "expense-amount";
      amount.textContent = formatChf(expense.amount_rappen);
      header.appendChild(title);
      header.appendChild(amount);

      var meta = document.createElement("div");
      meta.className = "expense-meta";
      meta.textContent = expense.date + " \u00b7 paid by " + flatmateName(expense.payer_id);

      var shares = document.createElement("div");
      shares.className = "expense-shares";
      var shareTexts = (expense.sharers || []).map(function (flatmateId) {
        var share = expense.shares ? expense.shares[String(flatmateId)] : 0;
        return flatmateName(flatmateId) + " " + formatChf(share);
      });
      shares.textContent = "shared by " + shareTexts.join(", ");

      var remove = document.createElement("button");
      remove.type = "button";
      remove.className = "delete";
      remove.textContent = "Delete";
      remove.addEventListener("click", function () {
        requestDelete(expense);
      });

      item.appendChild(header);
      item.appendChild(meta);
      item.appendChild(shares);
      item.appendChild(remove);
      list.appendChild(item);
    });
  }

  function loadExpenses() {
    return api("/api/expenses").then(function (expenses) {
      renderExpenses(expenses);
    });
  }

  function requestDelete(expense) {
    var confirmed = window.confirm('Delete "' + expense.description + '"? This cannot be undone.');
    if (!confirmed) {
      return;
    }
    api("/api/expenses/" + expense.id, { method: "DELETE" })
      .then(function () {
        return refreshAfterChange();
      })
      .catch(function (error) {
        window.alert(error.message);
      });
  }

  // --- balances ----------------------------------------------------------

  function renderBalances(balances) {
    var list = byId("balance-list");
    list.innerHTML = "";
    if (!balances || !balances.length) {
      list.appendChild(emptyMessage("No flatmates found."));
      return;
    }
    balances.forEach(function (balance) {
      var item = document.createElement("li");
      item.className = "balance" + (balance.net_rappen < 0 ? " owing" : balance.net_rappen > 0 ? " getting-back" : " settled");
      var name = document.createElement("span");
      name.className = "balance-name";
      name.textContent = balance.name;
      var amount = document.createElement("span");
      amount.className = "balance-amount";
      amount.textContent = formatChf(balance.net_rappen);
      var label = document.createElement("span");
      label.className = "balance-label";
      if (balance.net_rappen < 0) {
        label.textContent = "owes money";
      } else if (balance.net_rappen > 0) {
        label.textContent = "gets money back";
      } else {
        label.textContent = "settled up";
      }
      item.appendChild(name);
      item.appendChild(amount);
      item.appendChild(label);
      list.appendChild(item);
    });
  }

  function loadBalances() {
    return api("/api/balances").then(function (balances) {
      renderBalances(balances);
    });
  }

  // --- settle up ---------------------------------------------------------

  function renderTransfers(transfers) {
    var list = byId("transfer-list");
    list.innerHTML = "";
    if (!transfers || !transfers.length) {
      list.appendChild(emptyMessage("Everyone is settled up."));
      return;
    }
    transfers.forEach(function (transfer) {
      var item = document.createElement("li");
      item.className = "transfer";
      item.textContent = flatmateName(transfer.from_id) + " pays " + flatmateName(transfer.to_id) + " " + formatChf(transfer.amount_rappen);
      list.appendChild(item);
    });
  }

  function loadSettleUp() {
    return api("/api/settle-up").then(function (transfers) {
      renderTransfers(transfers);
    });
  }

  // --- form --------------------------------------------------------------

  function showFormError(message) {
    byId("form-error").textContent = message || "";
  }

  function selectedSharerIds() {
    var checkboxes = byId("sharers").querySelectorAll("input[type=checkbox]");
    var ids = [];
    Array.prototype.forEach.call(checkboxes, function (checkbox) {
      if (checkbox.checked) {
        ids.push(Number(checkbox.value));
      }
    });
    return ids;
  }

  function handleSubmit(event) {
    event.preventDefault();
    showFormError("");

    var amountRappen = parseChfToRappen(byId("amount").value);
    if (amountRappen === null) {
      showFormError("Enter a valid amount in CHF, for example 12.50");
      return;
    }
    if (amountRappen <= 0) {
      showFormError("Amount must be greater than zero");
      return;
    }
    var description = byId("description").value.trim();
    if (!description) {
      showFormError("Description is required");
      return;
    }
    var date = byId("date").value;
    if (!date) {
      showFormError("Date is required");
      return;
    }
    var sharers = selectedSharerIds();
    if (!sharers.length) {
      showFormError("Select at least one flatmate to share the expense");
      return;
    }

    var payload = {
      payer_id: Number(byId("payer").value),
      amount_rappen: amountRappen,
      description: description,
      date: date,
      sharers: sharers
    };

    api("/api/expenses", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    })
      .then(function () {
        byId("amount").value = "";
        byId("description").value = "";
        return refreshAfterChange();
      })
      .catch(function (error) {
        showFormError(error.message);
      });
  }

  // --- view handling ------------------------------------------------------

  function showView(view) {
    state.activeView = view;
    var tabs = document.querySelectorAll(".tab");
    Array.prototype.forEach.call(tabs, function (tab) {
      tab.classList.toggle("active", tab.getAttribute("data-view") === view);
    });
    var views = document.querySelectorAll(".view");
    Array.prototype.forEach.call(views, function (section) {
      section.classList.toggle("active", section.id === "view-" + view);
    });
    refreshAfterChange();
  }

  function refreshAfterChange() {
    var tasks = [loadExpenses()];
    if (state.activeView === "balances") {
      tasks.push(loadBalances());
    } else if (state.activeView === "settle-up") {
      tasks.push(loadSettleUp());
    }
    return Promise.all(tasks).catch(function (error) {
      showFormError(error.message);
    });
  }

  function loadFlatmates() {
    return api("/api/flatmates").then(function (flatmates) {
      state.flatmates = flatmates || [];
      renderFlatmates();
    });
  }

  function bindEvents() {
    byId("expense-form").addEventListener("submit", handleSubmit);
    byId("current-user").addEventListener("change", handleCurrentUserChange);
    var tabs = document.querySelectorAll(".tab");
    Array.prototype.forEach.call(tabs, function (tab) {
      tab.addEventListener("click", function () {
        showView(tab.getAttribute("data-view"));
      });
    });
  }

  function init() {
    byId("date").value = todayIso();
    bindEvents();
    loadFlatmates()
      .then(function () {
        return loadExpenses();
      })
      .catch(function (error) {
        showFormError(error.message);
      });
  }

  document.addEventListener("DOMContentLoaded", init);
})();
