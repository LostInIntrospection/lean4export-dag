/-
  export_module_map.lean
  Exports ground-truth module provenance (`decl_id \t scope \t module_name`) for every constant
  in a compiled Lean 4 environment by checking each imported module's `.olean` origin:
    - `lean_core` : Lean toolchain sysroot (`Init`, `Std`, `Lean`, `Lake`, and kernel primitives)
    - `mathlib`   : External Lake packages (`.lake/packages/*`: Mathlib, Batteries, Aesop, Qq, etc.)
    - `project`   : Target repository's own compiled `.olean` modules (regardless of reopened namespaces!)

  No host filesystem paths are written to the output file.

  Usage:
    lake env lean --run scripts/export_module_map.lean <output.tsv> <RootModule1> [<RootModule2> ...]
-/
import Lean

open Lean

private def hasSubstr (s sub : String) : Bool :=
  (s.splitOn sub).length > 1

private def classifyModulePath (modName : Name) (oleanPath : System.FilePath) : String :=
  let p := oleanPath.toString.replace "\\" "/"
  if hasSubstr p "/.lake/packages/" || hasSubstr p "/lake-packages/" then
    "mathlib"
  else if hasSubstr p "/toolchains/" then
    "lean_core"
  else
    let root := modName.getRoot.toString
    if root == "Init" || root == "Std" || root == "Lean" || root == "Lake" then
      "lean_core"
    else if root == "Mathlib" || root == "Batteries" || root == "Aesop" || root == "Qq" || root == "Plausible" || root == "ProofWidgets" then
      "mathlib"
    else
      "project"

unsafe def main (args : List String) : IO Unit := do
  match args with
  | outPath :: modNames =>
    if modNames.isEmpty then
      throw <| IO.userError "Usage: export_module_map.lean <output.tsv> <Mod1> [<Mod2> ...]"
    initSearchPath (← findSysroot)
    let imports := modNames.toArray.map fun s => ({ module := s.toName } : Import)
    enableInitializersExecution
    let env ← importModules imports {} (trustLevel := 1024)
    let modArr := env.header.moduleNames
    let mut modInfo : Array (String × String) := Array.mkEmpty modArr.size
    for modName in modArr do
      let olean ← findOLean modName
      let scope := classifyModulePath modName olean
      modInfo := modInfo.push (scope, modName.toString)

    let handle ← IO.FS.Handle.mk outPath IO.FS.Mode.write
    handle.putStr "decl_id\tscope\tdefining_module\n"
    let mut total : Nat := 0
    let mut projCount : Nat := 0
    let mut mathlibCount : Nat := 0
    let mut coreCount : Nat := 0
    for (cname, _) in env.constants.map₁.toList do
      let (scope, mname) := match env.getModuleIdxFor? cname with
        | some idx => modInfo[idx.toNat]!
        | none => ("lean_core", "_kernel")
      handle.putStr s!"{cname.toString}\t{scope}\t{mname}\n"
      total := total + 1
      if scope == "project" then projCount := projCount + 1
      else if scope == "mathlib" then mathlibCount := mathlibCount + 1
      else coreCount := coreCount + 1
    handle.flush
    IO.println s!"Exported {total} constants (project={projCount}, mathlib={mathlibCount}, lean_core={coreCount})"
  | [] =>
    throw <| IO.userError "Usage: export_module_map.lean <output.tsv> <Mod1> [<Mod2> ...]"
