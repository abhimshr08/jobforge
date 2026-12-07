from jobforge.skills import canonical, find_skills


def test_javascript_does_not_match_java():
    found = find_skills("We build with JavaScript and TypeScript daily.")
    assert "JavaScript" in found
    assert "Java" not in found


def test_cpp_and_csharp_boundaries():
    assert "C++" in find_skills("Experience with C++ and low-level systems")
    assert "C#" in find_skills("We use C# and .NET")
    assert canonical("csharp") == "C#"


def test_multiword_alias():
    found = find_skills("Strong Postgres and Kubernetes (k8s) experience")
    assert "PostgreSQL" in found
    assert "Kubernetes" in found


def test_plain_text_has_no_skills():
    assert find_skills("We value kindness and curiosity.") == {}
