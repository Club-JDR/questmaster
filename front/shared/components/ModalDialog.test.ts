import { mount } from "@vue/test-utils";
import { afterEach, describe, expect, it } from "vitest";
import { defineComponent, h, nextTick, ref } from "vue";

import ModalDialog from "./ModalDialog.vue";

function host(slot: () => ReturnType<typeof h>[]) {
  const open = ref(false);
  const Host = defineComponent({
    setup: () => () =>
      h(
        ModalDialog,
        { title: "Signalement", open: open.value, "onUpdate:open": (value: boolean) => (open.value = value) },
        { default: slot },
      ),
  });
  return { open, wrapper: mount(Host, { attachTo: document.body }) };
}

describe("ModalDialog", () => {
  afterEach(() => {
    document.body.innerHTML = "";
  });

  it("moves the focus to its first field when the browser leaves it outside (WebKit)", async () => {
    const { open, wrapper } = host(() => [h("p", "Texte"), h("textarea", { id: "facts" }), h("button", "Envoyer")]);
    open.value = true;
    await nextTick();
    await nextTick();

    expect(document.activeElement).toBe(wrapper.find("#facts").element);
  });

  it("prefers the field marked autofocus", async () => {
    const { open, wrapper } = host(() => [h("button", "Annuler"), h("input", { id: "name", autofocus: true })]);
    open.value = true;
    await nextTick();
    await nextTick();

    expect(document.activeElement).toBe(wrapper.find("#name").element);
  });

  it("leaves the focus where the browser put it, inside", async () => {
    const { open, wrapper } = host(() => [h("button", { id: "first" }, "Un"), h("button", { id: "second" }, "Deux")]);
    // As a browser that focused the dialog's content itself.
    const element = wrapper.find("dialog").element as HTMLDialogElement;
    element.showModal = function showModal() {
      this.setAttribute("open", "");
      (this.querySelector("#second") as HTMLElement).focus();
    };
    open.value = true;
    await nextTick();
    await nextTick();

    expect(document.activeElement).toBe(wrapper.find("#second").element);
  });
});
