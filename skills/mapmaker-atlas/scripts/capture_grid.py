"""Capture MapMaker OpenGL clip X,Y,W in the *actual* export view. Run in an isolated process."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import numpy as np

REFERENCE = "867e178d531e9f45e4626c674c0c4469255588f972dd1feb37d0fa435b89c6f6"

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    if not getattr(sys,"frozen",False): ap.add_argument("src", type=Path, help="Trusted scratch copy of matching MapMaker Python source folder")
    ap.add_argument("job", type=Path, help="JSON: dem, size, display, cap, quality")
    ap.add_argument("out", type=Path, help="New .npy file")
    args = ap.parse_args()
    j = json.loads(args.job.read_text(encoding="utf-8-sig"))
    w, h = j["size"]
    v = j["display"].copy()
    if min(w,h,j["cap"]) <= 0 or j["quality"] not in (0,1,2) or v.get("geo"):
        raise ValueError("Use the resolved GL display settings, positive dimensions and a non-Geo export")
    dem = Path(j["dem"])
    if not dem.is_absolute():
        dem = args.job.resolve().parent / dem
    if not dem.is_file() or args.out.exists():
        raise ValueError("Check DEM path or choose a new output")
    src = None if getattr(sys,"frozen",False) else args.src.resolve()
    if src and hashlib.sha256((src/"render.py").read_bytes()).hexdigest() != REFERENCE:
        raise ValueError("Different MapMaker renderer. Review vertex/mesh/optics and adapt in project copy first.")
    if src: sys.path.insert(0, str(src))
    import render as R
    engine = R.Renderer()
    ctx = engine.ctx
    vs = R.VS.replace("out vec2 uv;", "out vec2 uv;\nout vec4 projected;")
    start = vs.index(" int id=")
    end = vs.index(" float h=", start)
    vs = vs[:start] + """ int cols=int(grid.x)+1;
    uv=vec2(gl_VertexID%cols,gl_VertexID/cols)/grid;
    """ + vs[end:]
    vs = vs.replace("gl_Position=", "projected=gl_Position=")
    program = ctx.program(vertex_shader=vs, varyings=["projected"])
    vao = ctx.vertex_array(program, [])
    class Ready(Exception):
        pass
    def stop(_):
        raise Ready()
    v.update(texture="", hdr="")
    d = engine.load(str(dem), j["cap"])
    try:
        engine.draw(d, v, w, h, j["quality"], stop, sink=lambda _: None)
    except Ready:
        pass
    else:
        raise RuntimeError("Renderer did not signal the expected first tile")
    for key in program:
        if key != "projected" and not key.startswith("gl_"):
            program[key].value = engine.pr[key].value
    program["ts"].value = (1,1)
    program["toff"].value = (0,0)
    program["jitter"].value = (0,0)
    nx, ny = map(int, program["grid"].value)
    count = (nx+1)*(ny+1)
    buf = ctx.buffer(reserve=count*16)
    fb = ctx.simple_framebuffer((2,2))
    fb.use()
    vao.transform(buf, mode=R.gl.POINTS, vertices=count)
    a = np.frombuffer(buf.read(), dtype="f4").reshape(ny+1, nx+1, 4)
    err = ctx.error
    if err != "GL_NO_ERROR" or not np.isfinite(a).all() or a[:,:,3].min() <= 1e-6:
        raise ValueError("Invalid mesh or camera crosses viewing plane: "+err)
    with args.out.open("xb") as stream:
        np.save(stream, a[:,:,[0,1,3]], allow_pickle=False)
    print(engine.name, "mesh", nx,ny, "canvas", w,h, "cap", j["cap"],"quality",j["quality"])

if __name__ == "__main__":
    main()
