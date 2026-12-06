import React, { useEffect, useRef } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";

interface Viewport3DProps {
  glbBuffer: ArrayBuffer | null;
  selectedElementId: string | null;
  onSelectElement: (elementId: string | null) => void;
  sectionHeightM: number;
  shadowsEnabled: boolean;
  antialiasEnabled: boolean;
  measureMode: boolean;
  onMeasureResult: (distanceM: number | null) => void;
}

export const Viewport3D: React.FC<Viewport3DProps> = ({
  glbBuffer,
  selectedElementId,
  onSelectElement,
  sectionHeightM,
  shadowsEnabled,
  antialiasEnabled,
  measureMode,
  onMeasureResult,
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const sceneRef = useRef<THREE.Scene | null>(null);
  const modelGroupRef = useRef<THREE.Group | null>(null);
  const clipPlaneRef = useRef<THREE.Plane>(new THREE.Plane(new THREE.Vector3(0, -1, 0), sectionHeightM));
  const measurePointsRef = useRef<THREE.Vector3[]>([]);
  const measureLineRef = useRef<THREE.Line | null>(null);
  const rendererRef = useRef<THREE.WebGLRenderer | null>(null);
  const cameraRef = useRef<THREE.PerspectiveCamera | null>(null);
  const controlsRef = useRef<OrbitControls | null>(null);

  // Initialize Three.js WebGL2 scene
  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const scene = new THREE.Scene();
    scene.background = new THREE.Color("#0b0f14");
    sceneRef.current = scene;

    const camera = new THREE.PerspectiveCamera(45, el.clientWidth / Math.max(1, el.clientHeight), 0.05, 500);
    camera.position.set(8, 6, 8);
    cameraRef.current = camera;

    const renderer = new THREE.WebGLRenderer({ antialias: antialiasEnabled });
    renderer.setSize(el.clientWidth, el.clientHeight);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.localClippingEnabled = true;
    renderer.shadowMap.enabled = shadowsEnabled;
    rendererRef.current = renderer;
    el.appendChild(renderer.domElement);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.target.set(3, 1.2, -2);
    controlsRef.current = controls;

    const ambient = new THREE.AmbientLight(0xffffff, 0.7);
    scene.add(ambient);

    const dir = new THREE.DirectionalLight(0xffffff, 0.9);
    dir.position.set(10, 15, 10);
    dir.castShadow = shadowsEnabled;
    scene.add(dir);

    const grid = new THREE.GridHelper(30, 30, 0x30363d, 0x1f242c);
    scene.add(grid);

    const modelGroup = new THREE.Group();
    scene.add(modelGroup);
    modelGroupRef.current = modelGroup;

    let animId = 0;
    const animate = () => {
      animId = requestAnimationFrame(animate);
      controls.update();
      renderer.render(scene, camera);
    };
    animate();

    const onResize = () => {
      if (!el) return;
      camera.aspect = el.clientWidth / Math.max(1, el.clientHeight);
      camera.updateProjectionMatrix();
      renderer.setSize(el.clientWidth, el.clientHeight);
    };
    window.addEventListener("resize", onResize);

    return () => {
      cancelAnimationFrame(animId);
      window.removeEventListener("resize", onResize);
      controls.dispose();
      renderer.dispose();
      if (renderer.domElement.parentNode === el) {
        el.removeChild(renderer.domElement);
      }
    };
  }, [antialiasEnabled, shadowsEnabled]);

  // Update section clipping plane
  useEffect(() => {
    clipPlaneRef.current.constant = sectionHeightM;
  }, [sectionHeightM]);

  // Load GLB buffer into scene
  useEffect(() => {
    const group = modelGroupRef.current;
    if (!group) return;
    group.clear();
    if (!glbBuffer) return;

    const loader = new GLTFLoader();
    loader.parse(
      glbBuffer,
      "",
      (gltf) => {
        gltf.scene.traverse((obj) => {
          if (obj instanceof THREE.Mesh) {
            obj.castShadow = shadowsEnabled;
            obj.receiveShadow = shadowsEnabled;
            const mat = obj.material;
            if (Array.isArray(mat)) {
              mat.forEach((m) => {
                m.clippingPlanes = [clipPlaneRef.current];
                m.side = THREE.DoubleSide;
              });
            } else if (mat) {
              mat.clippingPlanes = [clipPlaneRef.current];
              mat.side = THREE.DoubleSide;
            }
          }
        });
        group.add(gltf.scene);

        // Auto-frame model
        const box = new THREE.Box3().setFromObject(gltf.scene);
        const center = new THREE.Vector3();
        box.getCenter(center);
        if (controlsRef.current) {
          controlsRef.current.target.copy(center);
          controlsRef.current.update();
        }
      },
      (err) => {
        console.error("Failed to parse GLB:", err);
      }
    );
  }, [glbBuffer, shadowsEnabled]);

  // Highlight selected element mesh
  useEffect(() => {
    const group = modelGroupRef.current;
    if (!group) return;
    group.traverse((obj) => {
      if (obj instanceof THREE.Mesh) {
        let cur: THREE.Object3D | null = obj;
        let matched = false;
        while (cur && cur !== group) {
          if (selectedElementId && cur.name === selectedElementId) {
            matched = true;
            break;
          }
          cur = cur.parent;
        }
        const mat = obj.material as THREE.MeshStandardMaterial;
        if (mat && "emissive" in mat) {
          mat.emissive.setHex(matched ? 0x1f6feb : 0x000000);
          mat.emissiveIntensity = matched ? 0.55 : 0.0;
        }
      }
    });
  }, [selectedElementId]);

  const handleCanvasClick = (evt: React.MouseEvent<HTMLDivElement>) => {
    const renderer = rendererRef.current;
    const camera = cameraRef.current;
    const group = modelGroupRef.current;
    const scene = sceneRef.current;
    if (!renderer || !camera || !group || !scene) return;

    const rect = renderer.domElement.getBoundingClientRect();
    const ndc = new THREE.Vector2(
      ((evt.clientX - rect.left) / rect.width) * 2 - 1,
      -((evt.clientY - rect.top) / rect.height) * 2 + 1
    );
    const raycaster = new THREE.Raycaster();
    raycaster.setFromCamera(ndc, camera);
    const hits = raycaster.intersectObjects(group.children, true);
    if (hits.length === 0) {
      if (!measureMode) onSelectElement(null);
      return;
    }

    if (measureMode) {
      const pt = hits[0].point.clone();
      const pts = measurePointsRef.current;
      pts.push(pt);
      if (pts.length === 2) {
        const dist = pts[0].distanceTo(pts[1]);
        onMeasureResult(Number(dist.toFixed(4)));
        if (measureLineRef.current) {
          scene.remove(measureLineRef.current);
        }
        const geom = new THREE.BufferGeometry().setFromPoints(pts);
        const line = new THREE.Line(geom, new THREE.LineBasicMaterial({ color: 0x3fb950 }));
        scene.add(line);
        measureLineRef.current = line;
        measurePointsRef.current = [];
      } else {
        onMeasureResult(null);
      }
      return;
    }

    let cur: THREE.Object3D | null = hits[0].object;
    while (cur && cur !== group) {
      if (cur.name && cur.name.length >= 8) {
        onSelectElement(cur.name);
        return;
      }
      cur = cur.parent;
    }
  };

  return (
    <div
      ref={containerRef}
      onClick={handleCanvasClick}
      style={{ width: "100%", height: "100%" }}
      aria-label="Interactive 3D Architectural Viewport"
      tabIndex={0}
    />
  );
};
