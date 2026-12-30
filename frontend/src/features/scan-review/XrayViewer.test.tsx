import { fireEvent, render, screen } from "@testing-library/react";

const loadImage = () => fireEvent.load(screen.getByAltText("Panoramic radiograph"));
import { XrayViewer } from "./XrayViewer";
import type { Finding } from "../../lib/types";

const finding = (id: string, status: Finding["review_status"]): Finding => ({
  id, scan_id: "s", patient_id: "p", quadrant: 3, tooth_id: 6, tooth_fdi: "36", disease: "Caries", disease_confidence: 0.8,
  box: [10, 20, 60, 90], review_status: status, confirmed_disease: null, dentist_notes: null,
});

test("boxes are drawn in image pixel coordinates and are clickable", () => {
  const onSelect = vi.fn();
  render(<XrayViewer src="x.png" width={700} height={350} findings={[finding("a", "pending"), finding("b", "rejected")]} selectedId="a" onSelect={onSelect} />);
  loadImage();
  const svg = screen.getByTestId("overlay");
  expect(svg.getAttribute("viewBox")).toBe("0 0 700 350");
  const rects = svg.querySelectorAll("rect");
  expect(rects).toHaveLength(2);
  expect(rects[0].getAttribute("width")).toBe("50");
  expect(rects[1].getAttribute("stroke-dasharray")).toBeTruthy();   // rejected = dashed
  fireEvent.click(rects[1]);
  expect(onSelect).toHaveBeenCalledWith("b");
});

test("without stored dimensions the overlay waits for the image", () => {
  render(<XrayViewer src="x.png" width={null} height={null} findings={[finding("a", "pending")]} selectedId={null} onSelect={() => {}} />);
  expect(screen.queryByTestId("overlay")).toBeNull();
});

test("missing teeth are dashed advisory boxes that do not capture clicks", () => {
  const onSelect = vi.fn();
  render(<XrayViewer src="x.png" width={700} height={350} findings={[finding("a", "pending")]}
    missing={[{ quadrant: 4, tooth_id: 6, tooth: "Tooth_6", tooth_fdi: "46", confidence: 0.8, bounded_by: ["45", "47"], gap_probability: 0.93, box: [100, 100, 140, 160] }]}
    selectedId={null} onSelect={onSelect} />);
  loadImage();
  const groups = screen.getAllByTestId("missing-tooth");
  expect(groups).toHaveLength(1);
  const rect = groups[0].querySelector("rect")!;
  expect(rect.getAttribute("stroke-dasharray")).toBeTruthy();
  expect(screen.getByText("Missing 46")).toBeTruthy();
  fireEvent.click(rect);
  expect(onSelect).not.toHaveBeenCalled();
});

test("zoom controls scale the viewport and reset returns to fit", () => {
  render(<XrayViewer src="x.png" width={700} height={350} findings={[finding("a", "pending")]} selectedId={null} onSelect={() => {}} />);
  const viewport = screen.getByTestId("viewport");
  fireEvent.click(screen.getByLabelText("Zoom in"));
  expect(viewport.style.transform).toContain("scale(1.25)");
  fireEvent.click(screen.getByLabelText("Reset zoom"));
  expect(viewport.style.transform).toContain("scale(1)");
});

test("a loading placeholder replaces the boxes until the radiograph arrives", () => {
  render(<XrayViewer src="x.png" width={700} height={350} findings={[finding("a", "pending")]} selectedId={null} onSelect={() => {}} />);
  expect(screen.getByRole("status").textContent).toContain("Loading radiograph");
  expect(screen.queryByTestId("overlay")).toBeNull();
  loadImage();
  expect(screen.queryByRole("status")).toBeNull();
  expect(screen.getByTestId("overlay")).toBeTruthy();
});

test("pressing on a box does not capture the pointer, so the click still reaches the box", () => {
  // Browsers retarget a click to whichever element holds pointer capture; capturing on
  // pointerdown made every box click land on the viewer instead (seen in a real browser).
  const onSelect = vi.fn();
  render(<XrayViewer src="x.png" width={700} height={350} findings={[finding("a", "pending")]} selectedId={null} onSelect={onSelect} />);
  loadImage();
  const viewer = screen.getByTestId("viewer");
  const capture = vi.fn();
  viewer.setPointerCapture = capture;
  const rect = screen.getByTestId("overlay").querySelector("rect")!;
  fireEvent.pointerDown(rect, { button: 0, pointerId: 1, clientX: 20, clientY: 30 });
  fireEvent.pointerUp(rect, { button: 0, pointerId: 1, clientX: 20, clientY: 30 });
  fireEvent.click(rect);
  expect(capture).not.toHaveBeenCalled();
  expect(onSelect).toHaveBeenCalledWith("a");
});

test("each box takes its finding's colour, and the dentist's relabel wins over the AI's", () => {
  const relabelled: Finding = { ...finding("b", "modified"), disease: "Caries", confirmed_disease: "Periapical Lesion", confirmed_tooth_fdi: "37" };
  render(<XrayViewer src="x.png" width={700} height={350} findings={[finding("a", "confirmed"), relabelled]} selectedId={null} onSelect={() => {}} />);
  loadImage();
  const [caries, periapical] = screen.getAllByTestId("finding-box");
  expect(caries.getAttribute("data-kind")).toBe("C");
  expect(caries.querySelector("rect")!.getAttribute("stroke")).toBe("#E69F00");
  expect(caries.querySelector("rect")!.getAttribute("stroke-dasharray")).toBeNull();   // agreed = solid
  expect(periapical.getAttribute("data-kind")).toBe("PA");
  expect(periapical.querySelector("rect")!.getAttribute("stroke")).toBe("#CC79A7");
  expect(periapical.textContent).toBe("PA 37");
});

describe("box editor", () => {
  // jsdom has no PointerEvent, so the coordinates and button of a synthetic pointer event would be lost.
  beforeAll(() => {
    if (!("PointerEvent" in globalThis)) {
      class PointerEventPolyfill extends MouseEvent {
        pointerId: number;
        constructor(type: string, init: PointerEventInit = {}) { super(type, init); this.pointerId = init.pointerId ?? 0; }
      }
      (globalThis as unknown as { PointerEvent: typeof PointerEventPolyfill }).PointerEvent = PointerEventPolyfill;
    }
  });

  // The overlay fills 700x350 screen pixels, one per image pixel.
  const draw = (draft: { box: number[] | null; color: string; findingId?: string }) => {
    const onDraftChange = vi.fn();
    render(<XrayViewer src="x.png" width={700} height={350} findings={[finding("a", "pending")]} selectedId={null} onSelect={() => {}}
      draft={draft} onDraftChange={onDraftChange} />);
    loadImage();
    const overlay = screen.getByTestId("overlay");
    overlay.getBoundingClientRect = () => ({ left: 0, top: 0, width: 700, height: 350, right: 700, bottom: 350, x: 0, y: 0, toJSON: () => ({}) });
    return { overlay, onDraftChange };
  };

  test("dragging draws a new box in image pixels, whichever way the drag goes", () => {
    const { overlay, onDraftChange } = draw({ box: null, color: "#fff" });
    fireEvent.pointerDown(overlay, { button: 0, pointerId: 1, clientX: 300, clientY: 200 });
    fireEvent.pointerMove(overlay, { pointerId: 1, clientX: 250.4, clientY: 120.6 });
    fireEvent.pointerUp(overlay, { pointerId: 1, clientX: 250, clientY: 120 });
    expect(onDraftChange).toHaveBeenLastCalledWith([250, 121, 300, 200]);
  });

  test("dragging the box moves it without leaving the image", () => {
    const { onDraftChange } = draw({ box: [10, 20, 60, 90], color: "#fff", findingId: "a" });
    const box = screen.getByTestId("draft-box").querySelector('[data-grip="move"]')!;
    fireEvent.pointerDown(box, { button: 0, pointerId: 1, clientX: 30, clientY: 40 });
    fireEvent.pointerMove(box, { pointerId: 1, clientX: 0, clientY: 50 });
    expect(onDraftChange).toHaveBeenLastCalledWith([0, 30, 50, 100]);   // stopped at the left edge
  });

  test("dragging a corner resizes only that corner", () => {
    const { onDraftChange } = draw({ box: [10, 20, 60, 90], color: "#fff", findingId: "a" });
    const corner = screen.getByTestId("draft-box").querySelector('[data-grip="se"]')!;
    fireEvent.pointerDown(corner, { button: 0, pointerId: 1, clientX: 60, clientY: 90 });
    fireEvent.pointerMove(corner, { pointerId: 1, clientX: 80, clientY: 110 });
    expect(onDraftChange).toHaveBeenLastCalledWith([10, 20, 80, 110]);
  });

  test("while editing, the finding boxes do not take clicks", () => {
    draw({ box: [10, 20, 60, 90], color: "#fff", findingId: "a" });
    expect(screen.getByTestId("finding-box").getAttribute("class")).toContain("pointer-events-none");
  });
});
