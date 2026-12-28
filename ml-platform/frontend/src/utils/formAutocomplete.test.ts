import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { disableBrowserFormAutocomplete } from "./formAutocomplete";

let observer: MutationObserver | null = null;

async function flushMutations(): Promise<void> {
  // MutationObserver 回调在微任务里异步触发。
  await new Promise((resolve) => setTimeout(resolve, 0));
}

beforeEach(() => {
  document.body.innerHTML = "";
  observer = disableBrowserFormAutocomplete();
});

afterEach(() => {
  observer?.disconnect();
  observer = null;
  document.body.innerHTML = "";
});

describe("disableBrowserFormAutocomplete", () => {
  it("pins autocomplete=off on newly appended text inputs", async () => {
    const input = document.createElement("input");
    input.type = "text";
    document.body.appendChild(input);
    await flushMutations();
    expect(input.getAttribute("autocomplete")).toBe("off");
  });

  it("pins inputs with no explicit type (defaults to text)", async () => {
    const input = document.createElement("input");
    document.body.appendChild(input);
    await flushMutations();
    expect(input.getAttribute("autocomplete")).toBe("off");
  });

  it("pins search inputs and inputs nested inside appended subtrees", async () => {
    const wrapper = document.createElement("div");
    const search = document.createElement("input");
    search.type = "search";
    wrapper.appendChild(search);
    document.body.appendChild(wrapper);
    await flushMutations();
    expect(search.getAttribute("autocomplete")).toBe("off");
  });

  it("leaves password inputs untouched", async () => {
    const input = document.createElement("input");
    input.type = "password";
    document.body.appendChild(input);
    await flushMutations();
    expect(input.hasAttribute("autocomplete")).toBe(false);
  });

  it("respects explicit autocomplete attributes set by the page", async () => {
    const input = document.createElement("input");
    input.type = "text";
    input.setAttribute("autocomplete", "on");
    document.body.appendChild(input);
    await flushMutations();
    expect(input.getAttribute("autocomplete")).toBe("on");
  });

  it("honors the data-keep-autocomplete opt-out", async () => {
    const input = document.createElement("input");
    input.type = "text";
    input.dataset.keepAutocomplete = "true";
    document.body.appendChild(input);
    await flushMutations();
    expect(input.hasAttribute("autocomplete")).toBe(false);
  });

  it("ignores non-text input types (number, checkbox, date)", async () => {
    const numberInput = document.createElement("input");
    numberInput.type = "number";
    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    const dateInput = document.createElement("input");
    dateInput.type = "date";
    document.body.append(numberInput, checkbox, dateInput);
    await flushMutations();
    expect(numberInput.hasAttribute("autocomplete")).toBe(false);
    expect(checkbox.hasAttribute("autocomplete")).toBe(false);
    expect(dateInput.hasAttribute("autocomplete")).toBe(false);
  });
});
