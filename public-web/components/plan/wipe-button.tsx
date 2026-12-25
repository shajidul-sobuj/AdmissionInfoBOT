"use client";

import { useRef } from "react";
import { Trash2 } from "lucide-react";
import { useSaved } from "@/lib/use-saved";

export function WipeButton() {
  const { wipe } = useSaved();
  const dialog = useRef<HTMLDialogElement>(null);
  return (
    <>
      <button type="button" className="btn" onClick={() => dialog.current?.showModal()}>
        <Trash2 aria-hidden="true" />
        Delete all my data
      </button>
      <dialog ref={dialog} aria-labelledby="wipe-h">
        <h2 id="wipe-h" className="text-lg font-semibold">
          সব মুছে ফেলবে?
        </h2>
        <p className="my-3">জিপিএ, সেভ করা ভার্সিটি, ডেডলাইন, সিলেবাস, কাগজের টিক আর থিম মুছে যাবে। আর ফেরত আনা যাবে না।</p>
        <div className="flex flex-wrap gap-2">
          <button type="button" className="btn" autoFocus onClick={() => dialog.current?.close()}>
            Cancel
          </button>
          <button
            type="button"
            className="btn btn-danger"
            onClick={() => {
              wipe();
              dialog.current?.close();
            }}
          >
            Yes, delete
          </button>
        </div>
      </dialog>
    </>
  );
}
