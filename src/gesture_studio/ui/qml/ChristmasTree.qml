import QtQuick

Item {
    id: tree
    property bool active: false
    property real elapsed: 0
    property double startedAt: 0
    property var needles: []
    property var bulbs: []
    property var ornaments: []
    property var flakes: []
    readonly property real sceneWidth: 640
    readonly property real sceneHeight: 560
    readonly property real growthDuration: 5.0
    readonly property real starTime: 10.5

    function randomGenerator(seed) {
        return function() {
            seed = (seed * 1664525 + 1013904223) >>> 0
            return seed / 4294967296
        }
    }

    function branchWidth(row) {
        return 2 + row * 0.46 + (row % 8) * 0.42
    }

    function buildScene() {
        const random = randomGenerator(1225)
        const greens = ["#145b3a", "#1c7850", "#2b9361", "#3cb879", "#76c7a0"]
        const glyphs = "vVxX+/\\"
        const cells = []
        const lights = []
        const balls = []
        const snow = []
        for (let row = 0; row < 40; row++) {
            const span = branchWidth(row)
            for (let col = -Math.floor(span); col <= Math.floor(span); col++) {
                if (Math.abs(col) > span - 0.65 && random() < 0.25) continue
                const x = 320 + col * 9
                const y = 101 + row * 9.6
                const birth = 0.55 + (39 - row) / 39 * 3.9 + random() * 0.24
                const shade = Math.min(4, Math.floor(random() * 3 + (1 - Math.abs(col) / (span + 1)) * 1.7))
                cells.push({x: x, y: y, birth: birth,
                             glyph: glyphs[Math.floor(random() * glyphs.length)], color: greens[shade]})
                const wave = row - 2.0 * Math.cos(col / span * Math.PI)
                if (row > 5 && Math.abs(wave / 7.5 - Math.round(wave / 7.5)) < 0.065 && random() < 0.74) {
                    lights.push({x: x, y: y, birth: 5 + (39 - row) * 0.09 + random() * 0.65,
                                 phase: random() * 6.28, warm: random() < 0.8})
                }
            }
        }

        const placements = [[8,-2],[11,3],[15,-5],[17,1],[19,7],[21,-3],[24,-9],
                            [25,5],[28,-4],[29,10],[31,-12],[33,0],[35,13],[37,-7],[38,5]]
        const colors = ["#fa5360", "#f3b64f", "#c4e7ff", "#e76478"]
        for (let i = 0; i < placements.length; i++) {
            const row = placements[i][0]
            balls.push({x: 320 + placements[i][1] * 9, y: 101 + row * 9.6,
                        birth: 7.6 + (39 - row) * 0.058 + random() * 0.5,
                        color: colors[i % colors.length], phase: random() * 6.28})
        }

        for (let i = 0; i < 145; i++) {
            snow.push({x: random() * sceneWidth, y: random() * sceneHeight,
                       speed: 8 + random() * 22, phase: random() * 6.28,
                       size: 4 + random() * 6, opacity: 0.22 + random() * 0.58,
                       glyph: random() < 0.28 ? "*" : (random() < 0.5 ? "+" : ".")})
        }
        needles = cells
        bulbs = lights
        ornaments = balls
        flakes = snow
    }

    function begin() {
        startedAt = Date.now()
        elapsed = 0
        foliage.requestPaint()
        animation.requestPaint()
    }

    onActiveChanged: {
        if (active) begin()
    }
    Component.onCompleted: buildScene()

    Timer {
        interval: 40
        repeat: true
        running: tree.active
        onTriggered: {
            const wasGrowing = tree.elapsed < tree.growthDuration
            tree.elapsed = (Date.now() - tree.startedAt) / 1000
            if (wasGrowing) foliage.requestPaint()
            animation.requestPaint()
        }
    }

    // Foliage becomes a stationary layer once the reveal is complete.
    Canvas {
        id: foliage
        anchors.fill: parent
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
        onPaint: {
            const ctx = getContext("2d")
            ctx.reset()
            ctx.clearRect(0, 0, width, height)
            const scale = Math.min(width / tree.sceneWidth, height / tree.sceneHeight)
            ctx.translate((width - tree.sceneWidth * scale) / 2, (height - tree.sceneHeight * scale) / 2)
            ctx.scale(scale, scale)
            ctx.textAlign = "center"
            ctx.textBaseline = "middle"
            ctx.font = "11px Consolas, monospace"
            for (let row = 0; row < 5; row++) {
                if (tree.elapsed < 0.12 + row * 0.07) continue
                for (let col = -2; col <= 2; col++) {
                    ctx.fillStyle = col === 0 ? "#a96d49" : "#7c4d36"
                    ctx.fillText("H", 320 + col * 8, 483 + row * 9)
                }
            }
            for (let i = 0; i < tree.needles.length; i++) {
                const n = tree.needles[i]
                if (tree.elapsed < n.birth) continue
                ctx.fillStyle = tree.elapsed - n.birth < 0.22 ? "#d5f0e6" : n.color
                ctx.fillText(n.glyph, n.x, n.y)
            }
        }
    }

    Canvas {
        id: animation
        anchors.fill: parent
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()

        function halo(ctx, x, y, radius, color, strength) {
            const gradient = ctx.createRadialGradient(x, y, 0, x, y, radius)
            gradient.addColorStop(0, color)
            gradient.addColorStop(1, "transparent")
            ctx.globalAlpha = strength
            ctx.fillStyle = gradient
            ctx.fillRect(x - radius, y - radius, radius * 2, radius * 2)
            ctx.globalAlpha = 1
        }

        onPaint: {
            const ctx = getContext("2d")
            ctx.reset()
            ctx.clearRect(0, 0, width, height)
            const scale = Math.min(width / tree.sceneWidth, height / tree.sceneHeight)
            ctx.translate((width - tree.sceneWidth * scale) / 2, (height - tree.sceneHeight * scale) / 2)
            ctx.scale(scale, scale)
            ctx.textAlign = "center"
            ctx.textBaseline = "middle"
            ctx.font = "11px Consolas, monospace"

            const time = tree.elapsed
            for (let i = 0; i < tree.bulbs.length; i++) {
                const light = tree.bulbs[i]
                if (time < light.birth) continue
                const twinkle = 0.35 + 0.65 * Math.pow(0.5 + 0.5 * Math.sin(time * 2.8 + light.phase), 2)
                const color = light.warm ? "#ffd483" : "#c5edff"
                halo(ctx, light.x, light.y, 17, color, twinkle * 0.55)
                ctx.globalAlpha = 0.55 + 0.45 * twinkle
                ctx.fillStyle = color
                ctx.fillText(twinkle > 0.75 ? "*" : "+", light.x, light.y)
                ctx.globalAlpha = 1
            }

            for (let i = 0; i < tree.ornaments.length; i++) {
                const ball = tree.ornaments[i]
                if (time < ball.birth) continue
                halo(ctx, ball.x, ball.y, 19, ball.color, 0.38 + Math.sin(time * 2 + ball.phase) * 0.1)
                ctx.fillStyle = ball.color
                for (let dy = -1; dy <= 1; dy++) {
                    for (let dx = -1; dx <= 1; dx++) {
                        ctx.fillText(dx === -1 && dy === -1 ? "*" : "o", ball.x + dx * 7, ball.y + dy * 8)
                    }
                }
            }

            if (time >= tree.starTime) {
                const reveal = Math.min(1, (time - tree.starTime) / 0.8)
                const pulse = 0.73 + 0.27 * Math.sin(time * 2.4)
                halo(ctx, 320, 64, 65, "#ffda78", reveal * pulse * 0.53)
                ctx.fillStyle = "#ffe8a0"
                ctx.globalAlpha = reveal
                const star = ["    *    ", "   ***   ", "   ***   ", "*********", "  *****  ", "  *****  ", " **   ** "]
                for (let row = 0; row < star.length; row++) {
                    for (let col = 0; col < star[row].length; col++) {
                        if (star[row][col] !== " ") ctx.fillText("*", 320 + (col - 4) * 8, 39 + row * 8)
                    }
                }
                ctx.globalAlpha = 1
            }

            for (let i = 0; i < tree.flakes.length; i++) {
                const flake = tree.flakes[i]
                const x = (flake.x + Math.sin(time * 0.4 + flake.phase) * 14 + tree.sceneWidth) % tree.sceneWidth
                const y = (flake.y + time * flake.speed) % tree.sceneHeight
                ctx.font = flake.size + "px Consolas, monospace"
                ctx.fillStyle = "#d3e9f5"
                ctx.globalAlpha = flake.opacity * (0.8 + 0.2 * Math.sin(time * 2 + flake.phase))
                ctx.fillText(flake.glyph, x, y)
            }
            ctx.globalAlpha = 1
        }
    }
}
