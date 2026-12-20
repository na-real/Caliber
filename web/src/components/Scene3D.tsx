import { useEffect, useRef, useState } from 'react';
import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import type { Experiment, MatrixCell } from '../types/analytics';

export type SceneMode = 'towers' | 'funnel' | 'terrain';

interface Scene3DProps {
  experiments: Experiment[];
  matrix: MatrixCell[];
  selectedCampaignId: string;
  onSelectCampaign: (campaignId: string) => void;
  mode: SceneMode;
  onModeChange: (mode: SceneMode) => void;
}

interface HoverInfo {
  x: number;
  y: number;
  title: string;
  subtitle: string;
  metrics: { label: string; value: string; tone?: 'pos' | 'neg' | 'warn' }[];
}

const DECISION_COLOR: Record<Experiment['decision'], number> = {
  SHIP: 0x059669,     // Emerald
  HOLD: 0xd97706,     // Amber
  EXTEND: 0x475569,   // Slate
  KILL: 0xdc2626,     // Crimson
};

const CAMERA_PRESETS: Record<'iso' | 'front' | 'top', { pos: [number, number, number]; target: [number, number, number] }> = {
  iso: { pos: [9.2, 6.4, 10.2], target: [0, 1.1, 0] },
  front: { pos: [0, 3.0, 13.0], target: [0, 1.2, 0] },
  top: { pos: [0.1, 13.5, 4.2], target: [0, 0, 0] },
};

function makeLabelSprite(text: string, color = '#334155', fontSize = 36, width = 320, height = 72): THREE.Sprite {
  const canvas = document.createElement('canvas');
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext('2d')!;
  ctx.clearRect(0, 0, width, height);
  ctx.font = `600 ${fontSize}px Inter, system-ui, sans-serif`;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillStyle = color;
  ctx.fillText(text, width / 2, height / 2);

  const tex = new THREE.CanvasTexture(canvas);
  tex.anisotropy = 4;
  tex.needsUpdate = true;
  const mat = new THREE.SpriteMaterial({ map: tex, transparent: true, depthWrite: false });
  const sprite = new THREE.Sprite(mat);
  sprite.scale.set(width / 120, height / 120, 1);
  return sprite;
}

export function Scene3D({
  experiments,
  matrix,
  selectedCampaignId,
  onSelectCampaign,
  mode,
  onModeChange,
}: Scene3DProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [hover, setHover] = useState<HoverInfo | null>(null);
  const [preset, setPreset] = useState<'iso' | 'front' | 'top'>('iso');

  const controlsRef = useRef<OrbitControls | null>(null);
  const cameraRef = useRef<THREE.PerspectiveCamera | null>(null);
  const desiredCamRef = useRef<{ pos: THREE.Vector3; target: THREE.Vector3 } | null>(null);
  const interactiveMeshesRef = useRef<THREE.Object3D[]>([]);

  const selectedExp = experiments.find((e) => e.campaign_id === selectedCampaignId) ?? experiments[0];

  const triggerPreset = (next: 'iso' | 'front' | 'top') => {
    setPreset(next);
    const p = CAMERA_PRESETS[next];
    desiredCamRef.current = {
      pos: new THREE.Vector3(...p.pos),
      target: new THREE.Vector3(...p.target),
    };
  };

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    const width = container.clientWidth || 800;
    const height = container.clientHeight || 420;

    // Scene
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0xeef2f6);
    scene.fog = new THREE.Fog(0xeef2f6, 20, 40);

    // Camera
    const camera = new THREE.PerspectiveCamera(34, width / height, 0.1, 100);
    camera.position.set(...CAMERA_PRESETS.iso.pos);
    cameraRef.current = camera;

    // Renderer
    const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' });
    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.05;
    container.appendChild(renderer.domElement);

    // Controls
    const controls = new OrbitControls(camera, renderer.domElement);
    controls.target.set(...CAMERA_PRESETS.iso.target);
    controls.enableDamping = true;
    controls.dampingFactor = 0.06;
    controls.maxPolarAngle = Math.PI / 2 - 0.04;
    controls.minDistance = 5.5;
    controls.maxDistance = 24;
    controls.update();
    controlsRef.current = controls;

    // Cancel camera tween if user drags manually
    controls.addEventListener('start', () => {
      desiredCamRef.current = null;
    });

    // Studio Lighting (architectural daylight)
    const hemi = new THREE.HemisphereLight(0xffffff, 0xcbd5e1, 1.05);
    scene.add(hemi);

    const keyLight = new THREE.DirectionalLight(0xfffdf8, 1.15);
    keyLight.position.set(10, 15, 9);
    keyLight.castShadow = true;
    keyLight.shadow.mapSize.width = 2048;
    keyLight.shadow.mapSize.height = 2048;
    keyLight.shadow.camera.near = 2;
    keyLight.shadow.camera.far = 36;
    keyLight.shadow.camera.left = -10;
    keyLight.shadow.camera.right = 10;
    keyLight.shadow.camera.top = 10;
    keyLight.shadow.camera.bottom = -10;
    keyLight.shadow.bias = -0.0005;
    scene.add(keyLight);

    const rimLight = new THREE.DirectionalLight(0xbde0fe, 0.55);
    rimLight.position.set(-10, 6, -8);
    scene.add(rimLight);

    // Ground plane
    const groundGeo = new THREE.PlaneGeometry(50, 50);
    const groundMat = new THREE.MeshStandardMaterial({
      color: 0xeaf0f6,
      roughness: 0.92,
      metalness: 0.0,
    });
    const ground = new THREE.Mesh(groundGeo, groundMat);
    ground.rotation.x = -Math.PI / 2;
    ground.position.y = -0.01;
    ground.receiveShadow = true;
    scene.add(ground);

    // Architectural grid
    const grid = new THREE.GridHelper(22, 22, 0xcbd5e1, 0xdbe3ec);
    grid.position.y = 0.001;
    scene.add(grid);

    // Dynamic data group
    const dataGroup = new THREE.Group();
    scene.add(dataGroup);
    const interactives: THREE.Object3D[] = [];
    const animBars: { mesh: THREE.Object3D; targetScaleY: number; delay: number; startY?: number }[] = [];

    if (mode === 'towers') {
      // Max CVR for proportional scaling
      const maxCvr = Math.max(
        ...experiments.map((e) => Math.max(e.conversion.ctrl_ci_high_pct, e.conversion.treat_ci_high_pct)),
        12
      );
      const scaleH = 4.2 / maxCvr;
      const spacing = 2.45;
      const startX = -((experiments.length - 1) * spacing) / 2;

      experiments.forEach((exp, idx) => {
        const x = startX + idx * spacing;
        const isSelected = exp.campaign_id === selectedCampaignId;

        // Chamfered plinth base
        const plinthMat = new THREE.MeshStandardMaterial({
          color: isSelected ? 0xffffff : 0xf1f5f9,
          roughness: 0.65,
          metalness: 0.05,
        });
        const plinth = new THREE.Mesh(new THREE.BoxGeometry(1.9, 0.14, 1.85), plinthMat);
        plinth.position.set(x, 0.07, 0);
        plinth.castShadow = true;
        plinth.receiveShadow = true;
        dataGroup.add(plinth);

        // Selection accent rail along front of plinth
        if (isSelected) {
          const rail = new THREE.Mesh(
            new THREE.BoxGeometry(1.9, 0.05, 0.09),
            new THREE.MeshStandardMaterial({ color: 0x003087, roughness: 0.35 })
          );
          rail.position.set(x, 0.15, 0.92);
          dataGroup.add(rail);
        }

        const ctrlH = Math.max(0.2, exp.conversion.ctrl_cvr_pct * scaleH);
        const treatH = Math.max(0.2, exp.conversion.treat_cvr_pct * scaleH);

        const hoverPayload = {
          title: `${exp.campaign_id} · ${exp.name}`,
          subtitle: `${exp.channel} · Decision: ${exp.decision}`,
          metrics: [
            { label: 'Control CVR', value: `${exp.conversion.ctrl_cvr_pct.toFixed(2)}%` },
            { label: 'Treatment CVR', value: `${exp.conversion.treat_cvr_pct.toFixed(2)}%` },
            {
              label: 'Relative Lift',
              value: `${exp.conversion.rel_lift_pct >= 0 ? '+' : ''}${exp.conversion.rel_lift_pct.toFixed(2)}%`,
              tone: (exp.conversion.rel_lift_pct > 0 ? 'pos' : 'neg') as 'pos' | 'neg',
            },
            {
              label: 'FDR q-value',
              value: exp.conversion.fdr_q_value < 0.0001 ? '< 0.0001' : exp.conversion.fdr_q_value.toFixed(4),
              tone: exp.srm.flagged ? ('warn' as const) : undefined,
            },
          ],
        };

        // Control tower (architectural matte slate)
        const ctrlMat = new THREE.MeshStandardMaterial({
          color: isSelected ? 0x64748b : 0x94a3b8,
          roughness: 0.42,
          metalness: 0.08,
        });
        const ctrlBar = new THREE.Mesh(new THREE.BoxGeometry(0.62, 1, 0.68), ctrlMat);
        ctrlBar.position.set(x - 0.39, 0.14 + ctrlH / 2, 0);
        ctrlBar.scale.y = 0.01;
        ctrlBar.castShadow = true;
        ctrlBar.receiveShadow = true;
        ctrlBar.userData = { campaignId: exp.campaign_id, hover: hoverPayload, baseColor: ctrlMat.color.getHex() };
        dataGroup.add(ctrlBar);
        interactives.push(ctrlBar);
        animBars.push({ mesh: ctrlBar, targetScaleY: ctrlH, delay: idx * 0.06 });

        // Treatment tower (semantic ceramic color)
        const treatHex = DECISION_COLOR[exp.decision];
        const treatMat = new THREE.MeshStandardMaterial({
          color: treatHex,
          roughness: 0.32,
          metalness: 0.12,
        });
        const treatBar = new THREE.Mesh(new THREE.BoxGeometry(0.62, 1, 0.68), treatMat);
        treatBar.position.set(x + 0.39, 0.14 + treatH / 2, 0);
        treatBar.scale.y = 0.01;
        treatBar.castShadow = true;
        treatBar.receiveShadow = true;
        treatBar.userData = { campaignId: exp.campaign_id, hover: hoverPayload, baseColor: treatHex };
        dataGroup.add(treatBar);
        interactives.push(treatBar);
        animBars.push({ mesh: treatBar, targetScaleY: treatH, delay: idx * 0.06 + 0.04 });

        // Subtle floating CI bracket above treatment tower
        const ciLowY = 0.14 + exp.conversion.treat_ci_low_pct * scaleH;
        const ciHighY = 0.14 + exp.conversion.treat_ci_high_pct * scaleH;
        const ciLineMat = new THREE.LineBasicMaterial({ color: 0x0f172a, transparent: true, opacity: 0.55 });
        const ciGeo = new THREE.BufferGeometry().setFromPoints([
          new THREE.Vector3(x + 0.39, ciLowY, 0.44),
          new THREE.Vector3(x + 0.39, ciHighY, 0.44),
          new THREE.Vector3(x + 0.25, ciHighY, 0.44),
          new THREE.Vector3(x + 0.53, ciHighY, 0.44),
        ]);
        const ciLine = new THREE.LineSegments(ciGeo, ciLineMat);
        dataGroup.add(ciLine);

        // Floor label
        const lbl = makeLabelSprite(exp.campaign_id, isSelected ? '#003087' : '#334155', 42, 220, 60);
        lbl.position.set(x, 0.26, 1.38);
        dataGroup.add(lbl);

        const subLbl = makeLabelSprite(
          `${exp.conversion.rel_lift_pct >= 0 ? '+' : ''}${exp.conversion.rel_lift_pct.toFixed(1)}%`,
          exp.decision === 'KILL' ? '#b91c1c' : exp.decision === 'SHIP' ? '#047857' : exp.decision === 'HOLD' ? '#b45309' : '#475569',
          36,
          220,
          56
        );
        subLbl.position.set(x + 0.39, 0.58 + treatH, 0);
        dataGroup.add(subLbl);
      });
    } else if (mode === 'funnel') {
      // 3D stepped conversion funnel for selected campaign
      const stages: { key: keyof Experiment['funnel']['control']; label: string }[] = [
        { key: 'assigned', label: 'Assigned' },
        { key: 'exposed', label: 'Exposed' },
        { key: 'viewed', label: 'Viewed' },
        { key: 'clicked', label: 'Clicked' },
        { key: 'converted', label: 'Converted' },
        { key: 'retained_30d', label: 'Retained 30d' },
      ];
      const maxVal = Math.max(selectedExp.funnel.control.assigned, selectedExp.funnel.treatment.assigned, 1);
      const spacingZ = 1.6;
      const startZ = -((stages.length - 1) * spacingZ) / 2;

      stages.forEach((st, idx) => {
        const z = startZ + idx * spacingZ;
        const cVal = selectedExp.funnel.control[st.key];
        const tVal = selectedExp.funnel.treatment[st.key];
        const cRatio = cVal / maxVal;
        const tRatio = tVal / maxVal;
        const cWidth = Math.max(0.45, cRatio * 3.8);
        const tWidth = Math.max(0.45, tRatio * 3.8);
        const h = 0.52;
        const y = 0.32 + (stages.length - 1 - idx) * 0.42;

        const hoverPayload = {
          title: `${st.label} · ${selectedExp.short_name}`,
          subtitle: 'Funnel stage comparison (Control vs. Treatment)',
          metrics: [
            { label: 'Control Users', value: `${cVal.toLocaleString()} (${(cRatio * 100).toFixed(1)}%)` },
            { label: 'Treatment Users', value: `${tVal.toLocaleString()} (${(tRatio * 100).toFixed(1)}%)` },
            {
              label: 'Arm Difference',
              value: `${tVal - cVal >= 0 ? '+' : ''}${(tVal - cVal).toLocaleString()}`,
              tone: (tVal >= cVal ? 'pos' : 'neg') as 'pos' | 'neg',
            },
          ],
        };

        const cMesh = new THREE.Mesh(
          new THREE.BoxGeometry(cWidth, h, 1.05),
          new THREE.MeshStandardMaterial({ color: 0x64748b, roughness: 0.38, metalness: 0.08 })
        );
        cMesh.position.set(-2.3, y, z);
        cMesh.castShadow = true;
        cMesh.receiveShadow = true;
        cMesh.userData = { campaignId: selectedExp.campaign_id, hover: hoverPayload, baseColor: 0x64748b };
        dataGroup.add(cMesh);
        interactives.push(cMesh);

        const tColor = DECISION_COLOR[selectedExp.decision];
        const tMesh = new THREE.Mesh(
          new THREE.BoxGeometry(tWidth, h, 1.05),
          new THREE.MeshStandardMaterial({ color: tColor, roughness: 0.32, metalness: 0.12 })
        );
        tMesh.position.set(2.3, y, z);
        tMesh.castShadow = true;
        tMesh.receiveShadow = true;
        tMesh.userData = { campaignId: selectedExp.campaign_id, hover: hoverPayload, baseColor: tColor };
        dataGroup.add(tMesh);
        interactives.push(tMesh);

        const lbl = makeLabelSprite(st.label, '#0f172a', 34, 280, 60);
        lbl.position.set(0, y + 0.1, z);
        dataGroup.add(lbl);
      });

      const cHead = makeLabelSprite('CONTROL', '#475569', 36, 260, 56);
      cHead.position.set(-2.3, 3.25, -4.0);
      dataGroup.add(cHead);
      const tHead = makeLabelSprite('TREATMENT', '#003087', 36, 260, 56);
      tHead.position.set(2.3, 3.25, -4.0);
      dataGroup.add(tHead);
    } else {
      // 3D Region x Channel Lift Matrix with translucent zero datum plane
      const regions = Array.from(new Set(matrix.map((m) => m.region)));
      const channels = Array.from(new Set(matrix.map((m) => m.channel)));
      const gapX = 1.65;
      const gapZ = 1.65;
      const startX = -((channels.length - 1) * gapX) / 2;
      const startZ = -((regions.length - 1) * gapZ) / 2;
      const datumY = 1.35;

      // Translucent zero-lift reference plane
      const datumGeo = new THREE.BoxGeometry(channels.length * gapX + 0.8, 0.04, regions.length * gapZ + 0.8);
      const datumMat = new THREE.MeshStandardMaterial({
        color: 0xffffff,
        transparent: true,
        opacity: 0.45,
        roughness: 0.2,
      });
      const datum = new THREE.Mesh(datumGeo, datumMat);
      datum.position.set(0, datumY, 0);
      dataGroup.add(datum);

      const maxLift = Math.max(...matrix.map((m) => Math.abs(m.rel_lift_pct)), 15);
      const scaleH = 2.0 / maxLift;

      matrix.forEach((cell, idx) => {
        const ci = channels.indexOf(cell.channel);
        const ri = regions.indexOf(cell.region);
        const x = startX + ci * gapX;
        const z = startZ + ri * gapZ;
        const lift = cell.rel_lift_pct;
        const h = Math.max(0.12, Math.abs(lift) * scaleH);
        const isPos = lift >= 0;
        const isSelected = cell.campaign_id === selectedCampaignId;

        const color = isPos
          ? lift >= 10
            ? 0x047857
            : 0x0070ba
          : lift <= -8
          ? 0xb91c1c
          : 0xd97706;

        const mat = new THREE.MeshStandardMaterial({
          color,
          roughness: 0.34,
          metalness: 0.1,
          emissive: isSelected ? new THREE.Color(color) : new THREE.Color(0x000000),
          emissiveIntensity: isSelected ? 0.18 : 0.0,
        });
        const bar = new THREE.Mesh(new THREE.BoxGeometry(0.92, 1, 0.92), mat);
        bar.position.set(x, isPos ? datumY + h / 2 : datumY - h / 2, z);
        bar.scale.y = 0.01;
        bar.castShadow = true;
        bar.receiveShadow = true;
        bar.userData = {
          campaignId: cell.campaign_id,
          baseColor: color,
          hover: {
            title: `${cell.region} × ${cell.channel}`,
            subtitle: `Linked to ${cell.campaign_id} · Click to inspect`,
            metrics: [
              { label: 'Control CVR', value: `${cell.ctrl_cvr_pct.toFixed(2)}%` },
              { label: 'Treatment CVR', value: `${cell.treat_cvr_pct.toFixed(2)}%` },
              {
                label: 'Segment Lift',
                value: `${lift >= 0 ? '+' : ''}${lift.toFixed(2)}%`,
                tone: (isPos ? 'pos' : 'neg') as 'pos' | 'neg',
              },
              { label: 'Net Revenue', value: `$${cell.net_rev_usd.toLocaleString()}` },
            ],
          },
        };
        dataGroup.add(bar);
        interactives.push(bar);
        animBars.push({ mesh: bar, targetScaleY: h, delay: idx * 0.018 });
      });

      channels.forEach((ch, ci) => {
        const lbl = makeLabelSprite(ch, '#334155', 30, 260, 56);
        lbl.position.set(startX + ci * gapX, 0.3, startZ + regions.length * gapZ - 0.55);
        dataGroup.add(lbl);
      });
      regions.forEach((rg, ri) => {
        const lbl = makeLabelSprite(rg === 'North America' ? 'N. America' : rg, '#334155', 30, 260, 56);
        lbl.position.set(startX - 1.55, datumY, startZ + ri * gapZ);
        dataGroup.add(lbl);
      });
    }

    interactiveMeshesRef.current = interactives;

    // Raycaster interaction
    const raycaster = new THREE.Raycaster();
    const pointer = new THREE.Vector2();
    let hoveredMesh: THREE.Mesh | null = null;

    const onPointerMove = (e: PointerEvent) => {
      const rect = renderer.domElement.getBoundingClientRect();
      pointer.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
      pointer.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
      raycaster.setFromCamera(pointer, camera);
      const hits = raycaster.intersectObjects(interactiveMeshesRef.current, false);

      if (hoveredMesh) {
        const mat = hoveredMesh.material as THREE.MeshStandardMaterial;
        mat.emissive.setHex(0x000000);
        mat.emissiveIntensity = 0;
        hoveredMesh = null;
      }

      if (hits.length > 0) {
        const obj = hits[0].object as THREE.Mesh;
        hoveredMesh = obj;
        const mat = obj.material as THREE.MeshStandardMaterial;
        mat.emissive.setHex(obj.userData.baseColor ?? 0x0070ba);
        mat.emissiveIntensity = 0.28;
        renderer.domElement.style.cursor = 'pointer';
        const info = obj.userData.hover;
        setHover({
          x: Math.min(rect.width - 250, Math.max(12, e.clientX - rect.left + 16)),
          y: Math.min(rect.height - 150, Math.max(12, e.clientY - rect.top - 12)),
          ...info,
        });
      } else {
        renderer.domElement.style.cursor = 'grab';
        setHover(null);
      }
    };

    const onPointerLeave = () => {
      setHover(null);
      renderer.domElement.style.cursor = 'grab';
    };

    const onClick = (e: MouseEvent) => {
      const rect = renderer.domElement.getBoundingClientRect();
      pointer.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
      pointer.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
      raycaster.setFromCamera(pointer, camera);
      const hits = raycaster.intersectObjects(interactiveMeshesRef.current, false);
      if (hits.length > 0) {
        const cid = hits[0].object.userData.campaignId as string | undefined;
        if (cid) onSelectCampaign(cid);
      }
    };

    renderer.domElement.addEventListener('pointermove', onPointerMove);
    renderer.domElement.addEventListener('pointerleave', onPointerLeave);
    renderer.domElement.addEventListener('click', onClick);

    // ResizeObserver
    const ro = new ResizeObserver((entries) => {
      for (const entry of entries) {
        const w = Math.max(300, entry.contentRect.width);
        const h = Math.max(260, entry.contentRect.height);
        camera.aspect = w / h;
        camera.updateProjectionMatrix();
        renderer.setSize(w, h);
      }
    });
    ro.observe(container);

    // Animation loop
    let rafId = 0;
    const clock = new THREE.Clock();

    const animate = () => {
      rafId = requestAnimationFrame(animate);
      const elapsed = clock.getElapsedTime();

      // Smooth spring entrance for bars
      for (const item of animBars) {
        const t = Math.min(1, Math.max(0, (elapsed - item.delay) / 0.55));
        const eased = 1 - Math.pow(1 - t, 3);
        item.mesh.scale.y = Math.max(0.01, item.targetScaleY * eased);
      }

      // Smooth camera preset transitions
      if (desiredCamRef.current) {
        camera.position.lerp(desiredCamRef.current.pos, 0.08);
        controls.target.lerp(desiredCamRef.current.target, 0.08);
        if (camera.position.distanceTo(desiredCamRef.current.pos) < 0.05) {
          desiredCamRef.current = null;
        }
      }

      controls.update();
      renderer.render(scene, camera);
    };
    animate();

    return () => {
      cancelAnimationFrame(rafId);
      ro.disconnect();
      renderer.domElement.removeEventListener('pointermove', onPointerMove);
      renderer.domElement.removeEventListener('pointerleave', onPointerLeave);
      renderer.domElement.removeEventListener('click', onClick);
      controls.dispose();
      renderer.dispose();
      if (container.contains(renderer.domElement)) {
        container.removeChild(renderer.domElement);
      }
    };
  }, [experiments, matrix, selectedCampaignId, mode, onSelectCampaign, selectedExp]);

  return (
    <div className="relative overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
      {/* Top Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 bg-white/95 px-4 py-2.5">
        <div className="flex items-center gap-2">
          <span className="inline-flex h-2 w-2 rounded-full bg-[#003087]" />
          <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Interactive 3D Experiment Stage
          </span>
          <span className="hidden text-xs text-slate-400 sm:inline">
            · Drag to orbit · Scroll to zoom · Click bars to inspect
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {/* Scene mode switch */}
          <div className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-0.5 text-xs font-medium">
            {([
              ['towers', 'Experiment Towers'],
              ['funnel', '3D Funnel'],
              ['terrain', 'Region × Channel'],
            ] as const).map(([m, label]) => (
              <button
                key={m}
                onClick={() => onModeChange(m)}
                className={`rounded-md px-2.5 py-1 transition ${
                  mode === m
                    ? 'bg-white text-[#003087] shadow-sm ring-1 ring-slate-200'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          {/* Camera presets */}
          <div className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-0.5 text-xs font-medium">
            {(['iso', 'front', 'top'] as const).map((p) => (
              <button
                key={p}
                onClick={() => triggerPreset(p)}
                className={`rounded-md px-2 py-1 capitalize transition ${
                  preset === p ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500 hover:text-slate-900'
                }`}
              >
                {p}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* 3D Canvas */}
      <div ref={containerRef} className="relative h-[400px] w-full bg-[#eef2f6] sm:h-[440px]" />

      {/* Subtle legend footer */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 bg-slate-50/70 px-4 py-2 text-[11px] text-slate-500">
        <div className="flex flex-wrap items-center gap-4">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-sm bg-slate-400" /> Control Arm
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-sm bg-emerald-600" /> Ship (Winner)
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-sm bg-amber-600" /> Hold (SRM Flag)
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-sm bg-slate-600" /> Extend (Low Power)
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-sm bg-red-600" /> Kill (Regression)
          </span>
        </div>
        <span className="font-mono text-[10px] text-slate-400">
          {mode === 'funnel' ? `Viewing ${selectedExp.campaign_id} · ${selectedExp.short_name}` : 'Three.js · Real SciPy & SQLite outputs'}
        </span>
      </div>

      {/* Dynamic Hover Tooltip */}
      {hover && (
        <div
          className="pointer-events-none absolute z-20 w-60 rounded-lg border border-slate-200 bg-white/95 p-3 shadow-lg backdrop-blur-sm"
          style={{ left: hover.x, top: hover.y }}
        >
          <div className="text-xs font-semibold text-slate-900">{hover.title}</div>
          <div className="mb-2 text-[11px] text-slate-500">{hover.subtitle}</div>
          <div className="space-y-1 border-t border-slate-100 pt-2">
            {hover.metrics.map((m) => (
              <div key={m.label} className="flex items-center justify-between text-[11px]">
                <span className="text-slate-500">{m.label}</span>
                <span
                  className={`font-mono font-semibold tabular ${
                    m.tone === 'pos'
                      ? 'text-emerald-700'
                      : m.tone === 'neg'
                      ? 'text-red-700'
                      : m.tone === 'warn'
                      ? 'text-amber-700'
                      : 'text-slate-900'
                  }`}
                >
                  {m.value}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
