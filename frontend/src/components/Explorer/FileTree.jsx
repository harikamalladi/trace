import { useMemo, useState } from "react";
import { displayName } from "../../repoName";
import "./FileTree.css";

// Turns ["src/click/core.py", "README.md"] into nested folders.
function buildTree(paths) {
  const root = { dirs: new Map(), files: [] };
  for (const path of paths) {
    const parts = path.split("/");
    let node = root;
    for (const dir of parts.slice(0, -1)) {
      if (!node.dirs.has(dir)) node.dirs.set(dir, { dirs: new Map(), files: [] });
      node = node.dirs.get(dir);
    }
    node.files.push(path);
  }
  return root;
}

function ancestors(path) {
  const parts = path.split("/");
  return parts.slice(0, -1).map((_, i) => parts.slice(0, i + 1).join("/"));
}

// Folders of tests, docs and examples aren't where the real code lives.
// Same folders the indexer skips (script/indexer.py SKIP_DIRS), e.g. FastAPI's docs_src/ tutorials.
const NOT_SOURCE = /(^|\/)(tests?|docs?|docs_src|examples?|build|dist)(\/|$)/;

// Open the folder holding the most Python source files, so the real code is one glance away.
function busiestPythonFolder(paths) {
  const counts = new Map();
  for (const p of paths) {
    if (!p.endsWith(".py") || NOT_SOURCE.test(p)) continue;
    const dir = p.split("/").slice(0, -1).join("/");
    counts.set(dir, (counts.get(dir) || 0) + 1);
  }
  let best = null;
  for (const [dir, n] of counts) if (!best || n > counts.get(best)) best = dir;
  return best ? ancestors(`${best}/x`) : [];
}

export default function FileTree({ width, repoName, files, error, currentPath, citedPaths, onOpenFile }) {
  const tree = useMemo(() => buildTree(files), [files]);
  const [opened, setOpened] = useState(() => new Set(busiestPythonFolder(files)));

  // The open file's folders always show, without needing a click.
  const expanded = useMemo(() => {
    const s = new Set(opened);
    if (currentPath) ancestors(currentPath).forEach((a) => s.add(a));
    return s;
  }, [opened, currentPath]);

  function toggle(dirPath) {
    const next = new Set(expanded);
    if (next.has(dirPath)) next.delete(dirPath);
    else next.add(dirPath);
    setOpened(next);
  }

  function renderNode(node, prefix, depth) {
    const dirNames = [...node.dirs.keys()].sort();
    const fileNames = [...node.files].sort();
    return (
      <>
        {dirNames.map((name) => {
          const dirPath = prefix ? `${prefix}/${name}` : name;
          const isOpen = expanded.has(dirPath);
          return (
            <li key={dirPath}>
              <button
                className="tree-row tree-dir"
                style={{ "--depth": depth }}
                aria-expanded={isOpen}
                onClick={() => toggle(dirPath)}
              >
                <span className="tree-caret" aria-hidden="true" />
                {name}
              </button>
              {isOpen && <ul>{renderNode(node.dirs.get(name), dirPath, depth + 1)}</ul>}
            </li>
          );
        })}
        {fileNames.map((path) => (
          <li key={path}>
            <button
              className={`tree-row tree-file ${path === currentPath ? "is-current" : ""}`}
              style={{ "--depth": depth }}
              aria-current={path === currentPath ? "true" : undefined}
              onClick={() => onOpenFile(path)}
            >
              {path.split("/").pop()}
              {citedPaths.has(path) && <span className="tree-cited" title="Cited in an answer" />}
            </button>
          </li>
        ))}
      </>
    );
  }

  return (
    <nav className="tree" style={{ width }} aria-label={`Files in ${displayName(repoName)}`}>
      <div className="tree-head">
        <span className="tree-repo">{displayName(repoName)}</span>
        <span className="tree-count">{files.length} files</span>
      </div>
      {error ? (
        <p className="tree-error">{error}</p>
      ) : (
        <ul className="tree-list">{renderNode(tree, "", 0)}</ul>
      )}
    </nav>
  );
}
