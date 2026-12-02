#!/bin/sh
# The build-running analysers (spec 309), run in the gate's sandbox with no network, in the tree's root: $1 names the tool.
# Each writes what its reader reads into $RUDNIK_OUT; the folder this file is in holds the fetched tools. The project's setup
# has filled $RUDNIK_DEPS: Maven's repository in m2, Gradle's home in gradle, NuGet's packages as its restore left them.
# Exit 2 is a build that could not analyse: the judge names the tool skipped, never the code clean.
tools=$(cd "$(dirname "$0")" && pwd) tool=${1:-} out=${RUDNIK_OUT:?} java=${JAVA_HOME:+$JAVA_HOME/bin/}
work=$(mktemp -d) || exit 2
trap 'rm -rf "$work"' EXIT
if [ -f pom.xml ]; then  # a policy plugin judges the project, not the change
    set -- mvn -B -q -o "-Dmaven.repo.local=$RUDNIK_DEPS/m2" -Drat.skip -Dcheckstyle.skip -Denforcer.skip -Dspotless.check.skip
elif [ -f build.gradle ] || [ -f build.gradle.kts ]; then
    export GRADLE_USER_HOME="$RUDNIK_DEPS/gradle"
    if [ -x gradlew ]; then set -- ./gradlew -q --offline --no-daemon; else set -- gradle -q --offline --no-daemon; fi
else
    set --
fi
case $tool in
error-prone)
    [ $# -gt 0 ] || { echo "build.sh: no pom.xml or build.gradle to build" >&2; exit 2; }
    # javac with Error Prone's plug-in, which the build forks for every compile; its diagnostics go to javac.txt as well
    {
        echo '#!/bin/sh'
        printf 'exec %sjavac' "$java"
        for p in api file main model parser processing tree util; do printf ' -J--add-exports=jdk.compiler/com.sun.tools.javac.%s=ALL-UNNAMED' "$p"; done
        printf ' -J--add-opens=jdk.compiler/com.sun.tools.javac.code=ALL-UNNAMED -J--add-opens=jdk.compiler/com.sun.tools.javac.comp=ALL-UNNAMED'
        printf ' -XDcompilePolicy=simple --should-stop=ifError=FLOW -XDaddTypeAnnotationsToSymbol=true'
        printf ' -processorpath "%s" -Xplugin:ErrorProne "$@" 2>> "%s/javac.txt"\n' "$(printf '%s:' "$tools"/error-prone/*.jar)" "$out"
    } > "$work/javac-ep" && chmod +x "$work/javac-ep" || exit 2
    if [ -f pom.xml ]; then  # Apache Commons' parent forks by its own commons.compiler.* properties, which beat maven.compiler.*
        "$@" compile -Dmaven.compiler.fork=true -Dmaven.compiler.showWarnings=true "-Dmaven.compiler.executable=$work/javac-ep" \
            -Dcommons.compiler.fork=true "-Dcommons.compiler.javac=$work/javac-ep" >&2
    else
        echo 'allprojects { tasks.withType(JavaCompile).configureEach { options.fork = true; options.forkOptions.executable = System.getenv("JAVAC_EP") } }' > "$work/ep.gradle"
        JAVAC_EP="$work/javac-ep" "$@" -I "$work/ep.gradle" classes >&2
    fi
    code=$?
    [ -f "$out/javac.txt" ] || { echo "build.sh: the build never ran javac with Error Prone" >&2; exit 2; }
    exit "$code" ;;
spotbugs)
    [ $# -gt 0 ] || { echo "build.sh: no pom.xml or build.gradle to build" >&2; exit 2; }
    if [ -f pom.xml ]; then "$@" compile >&2; else "$@" classes >&2; fi || exit 2
    find . \( -path '*/target/classes' -o -path '*/build/classes/java/main' \) -type d > "$work/classes"
    [ -s "$work/classes" ] || { echo "build.sh: the build left no classes" >&2; exit 2; }
    sources=$(find . -path '*/src/main/java' -type d | tr '\n' ':')
    set -- "$tools"/spotbugs/*.d/spotbugs-*/lib/spotbugs.jar
    [ $# -eq 1 ] && [ -f "$1" ] || { echo "build.sh: not one spotbugs.jar among the fetched tools" >&2; exit 2; }
    tr '\n' '\0' < "$work/classes" | xargs -0 "${java}java" -jar "$1" -textui -quiet -effort:max -sourcepath "$sources" -sarif="$out/spotbugs.sarif" >&2 ;;
roslyn)
    # every project's own SARIF log, by a props file MSBuild reads before each project's
    printf '%s\n' '<Project><PropertyGroup><ErrorLog>$(RudnikOut)/$(MSBuildProjectName).$([System.Guid]::NewGuid().ToString("N")).sarif,version=2.1</ErrorLog></PropertyGroup></Project>' > "$work/roslyn.props"
    # every solution in the tree, else every C# project: a changed file may belong to any one of them
    find . \( -name bin -o -name obj -o -name .git \) -prune -o \( -name '*.sln' -o -name '*.slnx' \) -type f -print | sort > "$work/targets"
    [ -s "$work/targets" ] || find . \( -name bin -o -name obj -o -name .git \) -prune -o -name '*.csproj' -type f -print | sort > "$work/targets"
    [ -s "$work/targets" ] || { echo "build.sh: no solution or C# project to build" >&2; exit 2; }
    code=0
    while IFS= read -r target; do
        dotnet build "$target" --no-restore --no-incremental -p:EnableNETAnalyzers=true -p:AnalysisLevel=latest-recommended \
            -p:TreatWarningsAsErrors=false -p:WarningsAsErrors= "-p:CustomBeforeMicrosoftCommonProps=$work/roslyn.props" \
            "-p:RudnikOut=$out" >&2
        status=$?
        if [ "$status" -gt "$code" ]; then code=$status; fi  # the worst exit is the run's
    done < "$work/targets"
    exit "$code" ;;
*)
    echo "build.sh: no tool ${tool:-named}: error-prone, spotbugs or roslyn" >&2
    exit 2 ;;
esac
