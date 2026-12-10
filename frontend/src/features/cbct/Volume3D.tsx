import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { ASSET_BASE, SEVERITY_COLOR, type CbctFinding, type CbctMeta, type Vec3 } from "./cbctData";

/**
 * 3D surface of the scanned jaws (bone isosurface extracted offline from the real volume),
 * with the simulated findings as spheres and the nerve canals as tubes.
 *
 * Mesh file: little-endian [uint32 vertexCount][uint32 triangleCount][float32 xyz * V][uint32 abc * T],
 * vertices in mm in the volume's LPS frame (origin at voxel 0,0,0).
 */
async function loadMesh(file: string): Promise<THREE.BufferGeometry> {
  const r = await fetch(`${ASSET_BASE}/${file}`);
  if (!r.ok) throw new Error(`Could not load ${file}`);
  const buf = await r.arrayBuffer();
  const head = new Uint32Array(buf, 0, 2);
  const [nv, nt] = [head[0], head[1]];
  const positions = new Float32Array(buf, 8, nv * 3);
  const indices = new Uint32Array(buf, 8 + nv * 12, nt * 3);
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.BufferAttribute(positions, 3));
  g.setIndex(new THREE.BufferAttribute(indices, 1));
  g.computeVertexNormals();
  return g;
}

export function Volume3D({ meta, findings, selectedId, onSelect, cursor, showCanal }: {
  meta: CbctMeta; findings: CbctFinding[]; selectedId: string | null; onSelect: (id: string) => void; cursor: Vec3; showCanal: boolean;
}) {
  const hostRef = useRef<HTMLDivElement>(null);
  const sceneRef = useRef<{ findings: THREE.Group; canals: THREE.Group; cursor: THREE.Mesh; render: () => void } | null>(null);
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const mm = (p: Vec3) => new THREE.Vector3(p[0] * meta.spacing[0], p[1] * meta.spacing[1], p[2] * meta.spacing[2]);

  // Build the scene once.
  useEffect(() => {
    const host = hostRef.current;
    if (!host) return;
    let disposed = false;
    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false });
    } catch {
      setStatus("error");
      return;
    }
    renderer.setPixelRatio(Math.min(2, globalThis.devicePixelRatio || 1));
    renderer.setClearColor(0x0b0b10);
    host.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(35, 1, 1, 5000);
    // LPS frame: rotate so superior is up and the face looks at the camera.
    const root = new THREE.Group();
    // LPS -> screen: superior up, anterior toward the camera, patient right on the screen's left.
    root.rotation.x = -Math.PI / 2;
    scene.add(root);
    const centre = new THREE.Vector3(...meta.dims.map((d, i) => (d * meta.spacing[i]) / 2) as Vec3);
    const offset = new THREE.Group();
    offset.position.copy(centre.clone().multiplyScalar(-1));
    root.add(offset);

    scene.add(new THREE.HemisphereLight(0xffffff, 0x334155, 1.2));
    const key = new THREE.DirectionalLight(0xffffff, 1.6);
    key.position.set(200, 300, 400);
    scene.add(key);
    const fill = new THREE.DirectionalLight(0xffeedd, 0.6);
    fill.position.set(-300, -100, 200);
    scene.add(fill);

    const findingsGroup = new THREE.Group();
    const canals = new THREE.Group();
    const cursorMesh = new THREE.Mesh(new THREE.SphereGeometry(1.6, 16, 16), new THREE.MeshBasicMaterial({ color: 0x38bdf8 }));
    offset.add(findingsGroup, canals, cursorMesh);

    const radius = centre.length();
    camera.position.set(0, radius * 0.15, radius * 2.4);
    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.target.set(0, 0, 0);

    const resize = () => {
      const w = host.clientWidth || 300;
      const h = host.clientHeight || 300;
      renderer.setSize(w, h, false);
      renderer.domElement.style.width = "100%";
      renderer.domElement.style.height = "100%";
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
    };
    resize();
    const ro = typeof ResizeObserver !== "undefined" ? new ResizeObserver(resize) : null;
    ro?.observe(host);

    let frame = 0;
    const loop = () => {
      if (disposed) return;
      controls.update();
      renderer.render(scene, camera);
      frame = requestAnimationFrame(loop);
    };
    loop();

    // Click a finding sphere to select it.
    const raycaster = new THREE.Raycaster();
    const onClick = (e: MouseEvent) => {
      const rect = renderer.domElement.getBoundingClientRect();
      const ndc = new THREE.Vector2(((e.clientX - rect.left) / rect.width) * 2 - 1, -((e.clientY - rect.top) / rect.height) * 2 + 1);
      raycaster.setFromCamera(ndc, camera);
      const hit = raycaster.intersectObjects(findingsGroup.children, false)[0];
      const id = hit?.object.userData.id as string | undefined;
      if (id) onSelectRef.current(id);
    };
    renderer.domElement.addEventListener("click", onClick);

    loadMesh(meta.mesh.file)
      .then((geom) => {
        if (disposed) return;
        const bone = new THREE.Mesh(geom, new THREE.MeshStandardMaterial({ color: 0xf1e9dc, roughness: 0.55, metalness: 0.05, transparent: true, opacity: 0.55, side: THREE.DoubleSide, depthWrite: false }));
        bone.renderOrder = 2;
        offset.add(bone);
        setStatus("ready");
        return meta.teeth_mesh ? loadMesh(meta.teeth_mesh.file) : null;
      })
      .then((teeth) => {
        if (disposed || !teeth) return;
        offset.add(new THREE.Mesh(teeth, new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.35, metalness: 0.1 })));
      })
      .catch(() => !disposed && setStatus("error"));

    sceneRef.current = { findings: findingsGroup, canals, cursor: cursorMesh, render: () => renderer.render(scene, camera) };
    return () => {
      disposed = true;
      cancelAnimationFrame(frame);
      ro?.disconnect();
      renderer.domElement.removeEventListener("click", onClick);
      controls.dispose();
      renderer.dispose();
      host.removeChild(renderer.domElement);
      sceneRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [meta]);

  const onSelectRef = useRef(onSelect);
  onSelectRef.current = onSelect;

  // Findings and canals follow the props.
  useEffect(() => {
    const s = sceneRef.current;
    if (!s) return;
    s.findings.clear();
    for (const f of findings) {
      const sel = f.id === selectedId;
      const m = new THREE.Mesh(
        new THREE.SphereGeometry(f.radius_mm, 32, 32),
        new THREE.MeshStandardMaterial({ color: SEVERITY_COLOR[f.severity], emissive: SEVERITY_COLOR[f.severity], emissiveIntensity: sel ? 0.9 : 0.35, transparent: true, opacity: sel ? 0.95 : 0.7 }),
      );
      m.position.copy(mm(f.center));
      m.userData.id = f.id;
      m.renderOrder = 1;
      s.findings.add(m);
    }
    s.canals.clear();
    if (showCanal) {
      for (const c of meta.nerve_canals) {
        if (c.points.length < 2) continue;
        const curve = new THREE.CatmullRomCurve3(c.points.map(mm));
        s.canals.add(new THREE.Mesh(new THREE.TubeGeometry(curve, 128, 1.3, 10, false), new THREE.MeshStandardMaterial({ color: 0xfacc15, emissive: 0xa16207, emissiveIntensity: 0.6 })));
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [findings, selectedId, showCanal, meta]);

  useEffect(() => {
    sceneRef.current?.cursor.position.copy(mm(cursor));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cursor]);

  return (
    <div className="flex h-full min-h-0 flex-col overflow-hidden rounded-xl bg-black ring-1 ring-white/10">
      <div className="flex items-center gap-2 px-2.5 py-1.5 text-xs text-white/80">
        <span className="h-2 w-2 rounded-full bg-amber-200" />
        <span className="font-semibold text-white">3D</span>
        <span className="text-white/50">drag to rotate · scroll to zoom · click a sphere</span>
      </div>
      <div ref={hostRef} className="relative min-h-0 flex-1">
        {status === "loading" && <p className="absolute inset-0 grid place-items-center text-xs text-white/60">Building 3D surface…</p>}
        {status === "error" && <p className="absolute inset-0 grid place-items-center px-4 text-center text-xs text-white/60">3D view unavailable on this device (WebGL).</p>}
      </div>
    </div>
  );
}
