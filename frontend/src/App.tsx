import React, { useEffect, useState } from "react";
import { Viewport3D } from "./components/Viewport3D";

interface HardwareInfo {
  cpu_count: number;
  total_ram_gb: number;
  available_ram_gb: number;
  gpu_names: string[];
  profile_name: string;
  degraded_mode: boolean;
  viewer_shadows_enabled: boolean;
  viewer_antialias_enabled: boolean;
}

interface ElementItem {
  id: string;
  type: string;
  name: string;
  dimensions_m: Record<string, number>;
  material: { name: string; color_hex: string; provenance: string };
  revision: number;
  approval_status: string;
  provenance: string;
}

interface Snapshot {
  project: { id: string; name: string; current_revision: number; approval_status: string };
  elements: ElementItem[];
  geometry_checksum: string;
  bounding_box_m: { min: number[]; max: number[] };
  total_volume_m3: number;
  validation_messages: string[];
}

export default function App() {
  const [role, setRole] = useState<"editor" | "viewer" | "approver">("editor");
  const [token, setToken] = useState<string>("");
  const [hardware, setHardware] = useState<HardwareInfo | null>(null);
  const [projectId, setProjectId] = useState<string>("");
  const [projectName, setProjectName] = useState<string>("A64 T0 Demo Project");
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [glbBuffer, setGlbBuffer] = useState<ArrayBuffer | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [instruction, setInstruction] = useState<string>(
    "Create a 6m x 4m single-story room with 3m wall height and a 1m x 2.1m door on the south wall"
  );
  const [pendingProposal, setPendingProposal] = useState<any>(null);
  const [errorMsg, setErrorMsg] = useState<string>("");
  const [statusMsg, setStatusMsg] = useState<string>("");
  const [sectionHeight, setSectionHeight] = useState<number>(5.0);
  const [measureMode, setMeasureMode] = useState<boolean>(false);
  const [measuredDist, setMeasuredDist] = useState<number | null>(null);
  const [showLicenses, setShowLicenses] = useState<boolean>(false);

  // Structured deterministic room builder state
  const [lengthM, setLengthM] = useState<number>(6.0);
  const [widthM, setWidthM] = useState<number>(4.0);
  const [heightM, setHeightM] = useState<number>(3.0);
  const [wallThickM, setWallThickM] = useState<number>(0.2);

  useEffect(() => {
    fetch("/api/v1/system/hardware")
      .then((r) => r.json())
      .then(setHardware)
      .catch(() => {});
  }, []);

  useEffect(() => {
    fetch("/api/v1/auth/token", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ user_id: `local_${role}`, role }),
    })
      .then((r) => r.json())
      .then((d) => setToken(d.access_token))
      .catch(() => {});
  }, [role]);

  const authHeaders = {
    "Content-Type": "application/json",
    Authorization: `Bearer ${token}`,
  };

  const refreshModel = async (pid: string, activeToken = token) => {
    const sRes = await fetch(`/api/v1/projects/${pid}`, {
      headers: { Authorization: `Bearer ${activeToken}` },
    });
    if (!sRes.ok) return;
    const snap: Snapshot = await sRes.json();
    setSnapshot(snap);
    if (snap.project.current_revision > 0) {
      const gRes = await fetch(`/api/v1/projects/${pid}/model.glb?rev=${snap.project.current_revision}`, {
        headers: { Authorization: `Bearer ${activeToken}` },
      });
      if (gRes.ok) {
        setGlbBuffer(await gRes.arrayBuffer());
      }
    }
  };

  const handleCreateProject = async () => {
    setErrorMsg("");
    setStatusMsg("");
    const res = await fetch("/api/v1/projects", {
      method: "POST",
      headers: authHeaders,
      body: JSON.stringify({ name: projectName }),
    });
    const data = await res.json();
    if (!res.ok) {
      setErrorMsg(data.detail || "Failed to create project");
      return;
    }
    setProjectId(data.id);
    setPendingProposal(null);
    setGlbBuffer(null);
    await refreshModel(data.id);
    setStatusMsg(`Created project ${data.id.slice(0, 8)} (rev 0)`);
  };

  const handleSendInstruction = async () => {
    if (!projectId) return;
    setErrorMsg("");
    setStatusMsg("");
    const res = await fetch(`/api/v1/projects/${projectId}/instruct`, {
      method: "POST",
      headers: authHeaders,
      body: JSON.stringify({ instruction }),
    });
    const data = await res.json();
    if (!res.ok) {
      setErrorMsg(data.detail || "AI instruction request failed");
      return;
    }
    setPendingProposal(data);
    if (data.proposal.status === "needs_clarification") {
      setStatusMsg(`Clarification needed: ${data.proposal.missing_fields.join(", ")}`);
    } else {
      setStatusMsg("Preview ready — review and confirm to commit revision.");
    }
  };

  const handleStructuredPreview = async () => {
    if (!projectId) return;
    setErrorMsg("");
    setStatusMsg("");
    const res = await fetch(`/api/v1/projects/${projectId}/operations/preview`, {
      method: "POST",
      headers: authHeaders,
      body: JSON.stringify({
        operations: [
          {
            op_type: "create_room",
            room_name: "Structured Room",
            length: { value: lengthM, unit: "m" },
            width: { value: widthM, unit: "m" },
            height: { value: heightM, unit: "m" },
            wall_thickness: { value: wallThickM, unit: "m" },
          },
          {
            op_type: "add_opening",
            opening_kind: "door",
            wall_side: "south",
            width: { value: 1.0, unit: "m" },
            height: { value: 2.1, unit: "m" },
            label: "South Door",
          },
        ],
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      setErrorMsg(data.detail || "Structured validation failed");
      return;
    }
    setPendingProposal(data);
    setStatusMsg("Deterministic geometry validated — confirm to save revision.");
  };

  const handleConfirmProposal = async () => {
    if (!projectId || !pendingProposal?.proposal?.proposal_id) return;
    setErrorMsg("");
    const res = await fetch(
      `/api/v1/projects/${projectId}/proposals/${pendingProposal.proposal.proposal_id}/confirm`,
      {
        method: "POST",
        headers: authHeaders,
        body: JSON.stringify({
          expected_revision: snapshot?.project.current_revision ?? 0,
        }),
      }
    );
    const data = await res.json();
    if (!res.ok) {
      setErrorMsg(data.detail || "Commit failed");
      return;
    }
    setPendingProposal(null);
    await refreshModel(projectId);
    setStatusMsg(`Committed revision ${data.project.current_revision}`);
  };

  const handleVerifyRoundtrip = async () => {
    if (!projectId) return;
    const res = await fetch(`/api/v1/projects/${projectId}/verify-roundtrip`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    const data = await res.json();
    if (data.consistent) {
      setStatusMsg(`Round-trip verified at rev ${data.revision} (delta=${data.volume_delta_m3} m³)`);
    } else {
      setErrorMsg("Round-trip consistency check failed!");
    }
  };

  const selectedElement = snapshot?.elements.find((e) => e.id === selectedId) || null;

  return (
    <div className="layout">
      <header className="topbar">
        <div className="row">
          <strong>A64 Architect AI — T0 MVP</strong>
          {hardware && (
            <span className="badge">
              {hardware.profile_name} ({hardware.cpu_count}T / {hardware.available_ram_gb}GB free)
            </span>
          )}
        </div>
        <div className="row">
          <label style={{ flexDirection: "row", alignItems: "center" }}>
            Role:
            <select value={role} onChange={(e) => setRole(e.target.value as any)}>
              <option value="editor">Editor</option>
              <option value="viewer">Viewer (Read-Only)</option>
              <option value="approver">Approver</option>
            </select>
          </label>
          <button className="secondary" onClick={() => setShowLicenses((s) => !s)}>
            OCCT / Licenses
          </button>
        </div>
      </header>

      <aside className="panel">
        <div className="card">
          <h3>1. Project & Revision</h3>
          <div className="row">
            <input value={projectName} onChange={(e) => setProjectName(e.target.value)} style={{ flex: 1 }} />
            <button onClick={handleCreateProject} disabled={!token}>
              New
            </button>
          </div>
          {snapshot && (
            <div style={{ marginTop: 8, fontSize: 12 }}>
              <div>
                ID: <code>{snapshot.project.id.slice(0, 8)}</code> | Rev: <strong>{snapshot.project.current_revision}</strong>
              </div>
              <div>
                Volume: {snapshot.total_volume_m3} m³ | Elements: {snapshot.elements.length}
              </div>
              <button className="secondary" style={{ marginTop: 6, width: "100%" }} onClick={handleVerifyRoundtrip}>
                Verify Save/Retrieve Round-Trip
              </button>
            </div>
          )}
        </div>

        <div className="card">
          <h3>2. Natural-Language AI Brain</h3>
          <textarea
            rows={3}
            value={instruction}
            onChange={(e) => setInstruction(e.target.value)}
            disabled={!projectId}
          />
          <button
            style={{ marginTop: 8, width: "100%" }}
            onClick={handleSendInstruction}
            disabled={!projectId}
          >
            Send AI Instruction (Cloud ModelGateway)
          </button>
        </div>

        <div className="card">
          <h3>3. Deterministic Parametric Builder</h3>
          <div className="grid2">
            <label>
              Length (m)
              <input type="number" step="0.1" value={lengthM} onChange={(e) => setLengthM(Number(e.target.value))} />
            </label>
            <label>
              Width (m)
              <input type="number" step="0.1" value={widthM} onChange={(e) => setWidthM(Number(e.target.value))} />
            </label>
            <label>
              Height (m)
              <input type="number" step="0.1" value={heightM} onChange={(e) => setHeightM(Number(e.target.value))} />
            </label>
            <label>
              Wall Thick (m)
              <input type="number" step="0.05" value={wallThickM} onChange={(e) => setWallThickM(Number(e.target.value))} />
            </label>
          </div>
          <button
            className="secondary"
            style={{ marginTop: 8, width: "100%" }}
            onClick={handleStructuredPreview}
            disabled={!projectId}
          >
            Validate & Preview Room + Door
          </button>
        </div>

        {pendingProposal && (
          <div className="card">
            <h3>Preview & Confirmation Gate</h3>
            <div style={{ fontSize: 12, marginBottom: 8 }}>{pendingProposal.proposal.explanation}</div>
            {pendingProposal.proposal.status === "ready_for_preview" ? (
              <button style={{ width: "100%" }} onClick={handleConfirmProposal}>
                Confirm & Commit Revision
              </button>
            ) : (
              <div className="banner-warn">
                Missing info: {pendingProposal.proposal.missing_fields?.join(", ")}
              </div>
            )}
          </div>
        )}

        {errorMsg && <div className="banner-error">{errorMsg}</div>}
        {statusMsg && <div className="banner-ok">{statusMsg}</div>}
      </aside>

      <main className="viewport-wrap">
        <Viewport3D
          glbBuffer={glbBuffer}
          selectedElementId={selectedId}
          onSelectElement={setSelectedId}
          sectionHeightM={sectionHeight}
          shadowsEnabled={hardware?.viewer_shadows_enabled ?? false}
          antialiasEnabled={hardware?.viewer_antialias_enabled ?? true}
          measureMode={measureMode}
          onMeasureResult={setMeasuredDist}
        />
        <div className="viewport-overlay">
          <div className="row">
            <label style={{ flexDirection: "row", alignItems: "center" }}>
              Section Y (m): {sectionHeight.toFixed(1)}
              <input
                type="range"
                min="0.2"
                max="5.0"
                step="0.1"
                value={sectionHeight}
                onChange={(e) => setSectionHeight(Number(e.target.value))}
              />
            </label>
            <button
              className="secondary"
              onClick={() => {
                setMeasureMode((m) => !m);
                setMeasuredDist(null);
              }}
            >
              {measureMode ? "Measure: ON (pick 2 pts)" : "Measure: OFF"}
            </button>
            {measuredDist !== null && <span className="badge">{measuredDist} m</span>}
          </div>
        </div>
      </main>

      <aside className="panel panel-right">
        <div className="card">
          <h3>Elements ({snapshot?.elements.length ?? 0})</h3>
          {snapshot?.elements.map((el) => (
            <div
              key={el.id}
              className={`el-item ${el.id === selectedId ? "active" : ""}`}
              onClick={() => setSelectedId(el.id)}
            >
              <strong>{el.name}</strong> <span className="badge">{el.type}</span>
            </div>
          ))}
        </div>

        {selectedElement && (
          <div className="card">
            <h3>Selected Component</h3>
            <div style={{ fontSize: 12, display: "grid", gap: 4 }}>
              <div>ID: <code>{selectedElement.id.slice(0, 12)}</code></div>
              <div>Type: {selectedElement.type}</div>
              <div>Material: {selectedElement.material.name}</div>
              <div>Revision: {selectedElement.revision}</div>
              <div>Approval: {selectedElement.approval_status}</div>
              <div>Provenance: <span className="badge">{selectedElement.provenance}</span></div>
              <div>Dimensions (m):</div>
              <pre style={{ margin: 0, fontSize: 11 }}>{JSON.stringify(selectedElement.dimensions_m, null, 2)}</pre>
            </div>
          </div>
        )}

        {showLicenses && (
          <div className="card">
            <h3>Open-Source License Notices</h3>
            <p style={{ fontSize: 11, color: "#9fb1c4", margin: 0 }}>
              This software uses <strong>Open CASCADE Technology (OCCT)</strong> via{" "}
              <code>cadquery-ocp-novtk</code> under LGPL-2.1 with the Open CASCADE Exception v1.0,{" "}
              <code>build123d</code> (Apache-2.0), and <code>Three.js</code> / <code>FastAPI</code> (MIT).
            </p>
          </div>
        )}
      </aside>
    </div>
  );
}
