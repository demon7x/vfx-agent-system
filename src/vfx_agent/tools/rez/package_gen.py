"""Generate Rez package.py files from templates."""

from __future__ import annotations


def generate_package_py(
    name: str,
    version: str,
    requires: list[str] | None = None,
    description: str = "",
    build_command: str = "cmake",
    authors: list[str] | None = None,
) -> str:
    """Generate a Rez package.py file content.

    Args:
        name: Package name.
        version: Package version string.
        requires: List of package dependencies.
        description: Package description.
        build_command: Build system to use.
        authors: List of package authors.

    Returns:
        String content of the package.py file.
    """
    lines = []
    lines.append(f'name = "{name}"')
    lines.append("")
    lines.append(f'version = "{version}"')
    lines.append("")

    if description:
        lines.append(f'description = "{description}"')
        lines.append("")

    if authors:
        author_str = ", ".join(f'"{a}"' for a in authors)
        lines.append(f"authors = [{author_str}]")
        lines.append("")

    if requires:
        req_str = ",\n    ".join(f'"{r}"' for r in requires)
        lines.append(f"requires = [\n    {req_str},\n]")
    else:
        lines.append("requires = []")
    lines.append("")

    # Build command
    if build_command == "cmake":
        lines.append('build_command = "cmake -S {root} -B {build_path} && cmake --build {build_path} --target install"')
    elif build_command == "python":
        lines.append('build_command = "python {root}/setup.py install --prefix={install_path}"')
    elif build_command == "copy":
        lines.append('build_command = "cp -r {root}/* {install_path}/"')
    else:
        lines.append(f'build_command = "{build_command}"')
    lines.append("")

    # Default function
    lines.append("def commands():")
    lines.append(f'    env.PATH.prepend("{{root}}/bin")')
    lines.append(f'    env.PYTHONPATH.prepend("{{root}}/python")')
    lines.append(f'    env.LD_LIBRARY_PATH.prepend("{{root}}/lib")')
    lines.append("")

    return "\n".join(lines)
