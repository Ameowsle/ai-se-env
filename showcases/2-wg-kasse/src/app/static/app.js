/* Implements: REQ-7, REQ-22, REQ-23, REQ-24, REQ-25 */
(function () {
  "use strict";

  const state = {
    members: [],
    selectedMemberId: null,
    expenses: [],
    balances: [],
    settleUp: [],
    settlements: [],
  };

  const $ = (id) => document.getElementById(id);

  function todayIso() {
    const now = new Date();
    const month = String(now.getMonth() + 1).padStart(2, "0");
    const day = String(now.getDate()).padStart(2, "0");
    return `${now.getFullYear()}-${month}-${day}`;
  }

  function formatChf(rappen) {
    return (Number(rappen) / 100).toFixed(2) + " CHF";
  }

  function formatSignedChf(rappen) {
    const value = Number(rappen);
    return (value > 0 ? "+" : "") + formatChf(value);
  }

  function memberName(memberId) {
    const member = state.members.find((entry) => entry.id === memberId);
    return member ? member.name : `Member ${memberId}`;
  }

  function showError(message) {
    const box = $("error");
    box.textContent = message;
    box.hidden = false;
  }

  function clearError() {
    const box = $("error");
    box.textContent = "";
    box.hidden = true;
  }

  async function api(path, options) {
    const response = await fetch(path, options || {});
    if (response.status === 204) {
      return null;
    }
    const text = await response.text();
    let payload = null;
    if (text) {
      try {
        payload = JSON.parse(text);
      } catch (error) {
        payload = null;
      }
    }
    if (!response.ok) {
      const message = payload && payload.error ? payload.error : `Request failed (${response.status})`;
      throw new Error(message);
    }
    return payload;
  }

  function fillMemberSelect(select, selectedId) {
    select.innerHTML = "";
    state.members.forEach((member) => {
      const option = document.createElement("option");
      option.value = String(member.id);
      option.textContent = member.name;
      select.appendChild(option);
    });
    if (selectedId !== null && selectedId !== undefined) {
      select.value = String(selectedId);
    }
  }

  function renderMembers() {
    const nameSelect = $("name-select");
    nameSelect.innerHTML = "";
    const placeholder = document.createElement("option");
    placeholder.value = "";
    placeholder.textContent = "- select your name -";
    nameSelect.appendChild(placeholder);
    state.members.forEach((member) => {
      const option = document.createElement("option");
      option.value = String(member.id);
      option.textContent = member.name;
      nameSelect.appendChild(option);
    });
    if (state.selectedMemberId !== null) {
      nameSelect.value = String(state.selectedMemberId);
    }

    fillMemberSelect($("expense-payer"), state.selectedMemberId);
    fillMemberSelect($("settlement-from"), state.selectedMemberId);
    fillMemberSelect($("settlement-to"), null);

    const container = $("expense-participants");
    container.innerHTML = "";
    state.members.forEach((member) => {
      const label = document.createElement("label");
      label.className = "participant";
      const checkbox = document.createElement("input");
      checkbox.type = "checkbox";
      checkbox.value = String(member.id);
      checkbox.dataset.memberId = String(member.id);
      checkbox.className = "participant-checkbox";
      checkbox.checked = state.selectedMemberId === member.id;
      label.appendChild(checkbox);
      label.appendChild(document.createTextNode(" " + member.name));
      container.appendChild(label);
    });
  }

  function selectParticipant(memberId) {
    document.querySelectorAll(".participant-checkbox").forEach((checkbox) => {
      if (checkbox.dataset.memberId === String(memberId)) {
        checkbox.checked = true;
      }
    });
  }

  function renderExpenses() {
    const list = $("expense-list");
    list.innerHTML = "";
    if (!state.expenses.length) {
      const empty = document.createElement("li");
      empty.className = "empty";
      empty.textContent = "No expenses yet.";
      list.appendChild(empty);
      return;
    }
    state.expenses.forEach((expense) => {
      const item = document.createElement("li");

      const title = document.createElement("div");
      title.className = "expense-title";
      const payerName = expense.payer_name || memberName(expense.payer_id);
      title.textContent = `${expense.description} - ${formatChf(expense.amount_rappen)} - paid by ${payerName} on ${expense.date}`;
      item.appendChild(title);

      const shares = document.createElement("div");
      shares.className = "expense-shares";
      const parts = (expense.participants || []).map(
        (participant) => `${participant.name || memberName(participant.id)} ${formatChf(participant.share_rappen)}`
      );
      shares.textContent = "Shares: " + parts.join(", ");
      item.appendChild(shares);

      const button = document.createElement("button");
      button.type = "button";
      button.className = "delete";
      button.textContent = "Delete";
      button.addEventListener("click", () => deleteExpense(expense));
      item.appendChild(button);

      list.appendChild(item);
    });
  }

  function renderBalances() {
    const list = $("balance-list");
    list.innerHTML = "";
    if (!state.balances.length) {
      const empty = document.createElement("li");
      empty.className = "empty";
      empty.textContent = "No balances yet.";
      list.appendChild(empty);
      return;
    }
    state.balances.forEach((entry) => {
      const item = document.createElement("li");
      if (state.selectedMemberId !== null && entry.id === state.selectedMemberId) {
        item.className = "highlight";
      }
      const name = document.createElement("span");
      name.textContent = entry.name;
      const amount = document.createElement("span");
      amount.textContent = formatSignedChf(entry.balance_rappen);
      item.appendChild(name);
      item.appendChild(amount);
      list.appendChild(item);
    });
  }

  function renderSettleUp() {
    const list = $("settle-up-list");
    list.innerHTML = "";
    if (!state.settleUp.length) {
      const empty = document.createElement("li");
      empty.className = "empty";
      empty.textContent = "Everyone is settled up.";
      list.appendChild(empty);
      return;
    }
    state.settleUp.forEach((transfer) => {
      const item = document.createElement("li");
      const fromName = transfer.from_name || memberName(transfer.from);
      const toName = transfer.to_name || memberName(transfer.to);
      item.textContent = `${fromName} pays ${toName} ${formatChf(transfer.amount)}`;
      list.appendChild(item);
    });
  }

  function renderSettlements() {
    const list = $("settlement-list");
    list.innerHTML = "";
    if (!state.settlements.length) {
      const empty = document.createElement("li");
      empty.className = "empty";
      empty.textContent = "No settlements recorded yet.";
      list.appendChild(empty);
      return;
    }
    state.settlements.forEach((settlement) => {
      const item = document.createElement("li");
      const fromName = settlement.from_name || memberName(settlement.from_id);
      const toName = settlement.to_name || memberName(settlement.to_id);
      const text = document.createElement("div");
      text.textContent = `${fromName} paid ${toName} ${formatChf(settlement.amount_rappen)} on ${settlement.date}`;
      item.appendChild(text);

      const button = document.createElement("button");
      button.type = "button";
      button.className = "delete";
      button.textContent = "Delete";
      button.addEventListener("click", () => deleteSettlement(settlement));
      item.appendChild(button);

      list.appendChild(item);
    });
  }

  async function deleteExpense(expense) {
    const confirmed = confirm(
      `Delete expense "${expense.description}" (${formatChf(expense.amount_rappen)})?\nThis cannot be undone.`
    );
    if (!confirmed) {
      return;
    }
    try {
      await api("/api/expenses/" + expense.id, { method: "DELETE" });
      clearError();
      await refresh();
    } catch (error) {
      showError("Could not delete expense: " + error.message);
    }
  }

  async function deleteSettlement(settlement) {
    const confirmed = confirm(
      `Delete settlement of ${formatChf(settlement.amount_rappen)}?\nThis cannot be undone.`
    );
    if (!confirmed) {
      return;
    }
    try {
      await api("/api/settlements/" + settlement.id, { method: "DELETE" });
      clearError();
      await refresh();
    } catch (error) {
      showError("Could not delete settlement: " + error.message);
    }
  }

  async function refresh() {
    try {
      const results = await Promise.all([
        api("/api/expenses"),
        api("/api/balances"),
        api("/api/settle-up"),
        api("/api/settlements"),
      ]);
      state.expenses = Array.isArray(results[0]) ? results[0] : [];
      state.balances = Array.isArray(results[1]) ? results[1] : [];
      state.settleUp = Array.isArray(results[2]) ? results[2] : [];
      state.settlements = Array.isArray(results[3]) ? results[3] : [];
      renderExpenses();
      renderBalances();
      renderSettleUp();
      renderSettlements();
    } catch (error) {
      showError("Could not refresh data: " + error.message);
    }
  }

  $("name-select").addEventListener("change", (event) => {
    state.selectedMemberId = event.target.value ? Number(event.target.value) : null;
    if (state.selectedMemberId !== null) {
      $("expense-payer").value = String(state.selectedMemberId);
      $("settlement-from").value = String(state.selectedMemberId);
      selectParticipant(state.selectedMemberId);
    }
    renderBalances();
  });

  $("expense-payer").addEventListener("change", (event) => {
    selectParticipant(event.target.value);
  });

  $("expense-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const participants = Array.from(document.querySelectorAll(".participant-checkbox:checked"))
      .map((checkbox) => Number(checkbox.value));
    const payload = {
      payer: Number($("expense-payer").value),
      amount: $("expense-amount").value.trim(),
      description: $("expense-description").value.trim(),
      date: $("expense-date").value || todayIso(),
      participants: participants,
    };
    try {
      await api("/api/expenses", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      clearError();
      $("expense-form").reset();
      $("expense-date").value = todayIso();
      fillMemberSelect($("expense-payer"), state.selectedMemberId);
      if (state.selectedMemberId !== null) {
        selectParticipant(state.selectedMemberId);
      }
      await refresh();
    } catch (error) {
      showError("Could not add expense: " + error.message);
    }
  });

  $("settlement-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const payload = {
      from: Number($("settlement-from").value),
      to: Number($("settlement-to").value),
      amount: $("settlement-amount").value.trim(),
      date: $("settlement-date").value || todayIso(),
    };
    try {
      await api("/api/settlements", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      clearError();
      $("settlement-form").reset();
      $("settlement-date").value = todayIso();
      fillMemberSelect($("settlement-from"), state.selectedMemberId);
      fillMemberSelect($("settlement-to"), null);
      await refresh();
    } catch (error) {
      showError("Could not record settlement: " + error.message);
    }
  });

  async function init() {
    $("expense-date").value = todayIso();
    $("settlement-date").value = todayIso();
    try {
      const members = await api("/api/members");
      state.members = Array.isArray(members) ? members : [];
      renderMembers();
    } catch (error) {
      showError("Could not load members: " + error.message);
    }
    await refresh();
  }

  init();
})();
