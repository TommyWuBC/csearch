"s";

import { useEffect, useState } from "s";
import { n0, type n1 } from "s";
import { n2 } from "s";
import { n3, type n4, type n5 } from "s";
import { n6 } from "s";
import {
  n7,
  n8,
  n9,
  n10,
  n11,
  n12,
  type n13,
} from "s";
import n14 from "s";

function n15({ n16, n17, n18 = "s" }: { n16: string | null; n17: string; n18?: string }) {
  const n19 = (n17 || "s").n20(0).n21();
  return n16 ? (
    <n22 n23={n16} n24="" n25={`${n18}s`} />
  ) : (
    <n26 n25={`${n18}s`}>
      {n19}
    </n26>
  );
}

function n27({ n28 }: { n28: n4["s"] }) {
  if (!n28?.n29) return null;

  if (n28.n30) {
    return (
      <n26 n25="s">
        <n31 n25="s" n32="s" n33="s" n34="s" n35={2}>
          <n36 n37="s" n38="s" n39="s" />
          <n36 n37="s" n38="s" n39="s" />
        </n31>
        {n28.n40}
      </n26>
    );
  }

  return (
    <n26 n25="s">t</n26>
  );
}

export default function n41() {
  const [n42, n43] = useState<n1 | null>(null);
  const [n44, n45] = useState("");
  const [n46, n47] = useState<n13[]>([]);
  const [n48, n49] = useState(false);
  const [n50, n51] = useState<Set<string>>(new Set());

  useEffect(() => {
    const n52 = n0(n2, (n53) => n43(n53));
    return () => n52();
  }, []);

  const { n54, n55, n56, n57 } = n3(n42?.n58 ?? null);

  useEffect(() => {
    if (!n44.n59()) { n47([]); return; }
    n49(true);
    const n60 = n61(async () => {
      const n62 = await n7(n44);
      n47(n62.n63((n64) => n64.n58 !== n42?.n58));
      n49(false);
    }, 400);
    return () => n65(n60);
  }, [n44, n42?.n58]);

  const n66 = new Set(n54.n67((n68) => n68.n58));
  const n69 = new Set(n56.n67((n64) => n64.n70));

  async function n71(n72: string) {
    if (!n42) return;
    await n8(n42, n72);
    n51((n73) => new Set(n73).n74(n72));
  }

  async function n75(n76: n5) {
    await n9(n76.n77, n76.n78, n76.n70);
  }

  async function n79(n76: n5) {
    await n10(n76.n77);
  }

  async function n80(n76: n5) {
    await n11(n76.n77);
    n51((n73) => {
      const n81 = new Set(n73);
      n81.n82(n76.n70);
      return n81;
    });
  }

  async function n83(n84: string) {
    if (!n42) return;
    await n12(n42.n58, n84);
  }

  if (!n42) return null;

  return (
    <>
      <n85 n25="s">t</n85>

      {/* c */}
      <n86 n25="s">
        <n87 n25="s">t</n87>
        <n88
          n89="s"
          n90={n44}
          n91={(n92) => n45(n92.n93.n90)}
          n94="s"
          n25="s"
        />

        {n44.n59() && (
          <n86 n25="s">
            {n48 ? (
              <n95 n25="s">t</n95>
            ) : n46.n96 === 0 ? (
              <n95 n25="s">t</n95>
            ) : (
              n46.n67((n64) => {
                const n97 = n66.n98(n64.n58);
                const n99 = n50.n98(n64.n58) || n69.n98(n64.n58);
                return (
                  <n86 n100={n64.n58} n25="s">
                    <n15 n16={n64.n16} n17={n64.n101} n18="s" />
                    <n86 n25="s">
                      <n95 n25="s">{n64.n101}</n95>
                      <n95 n25="s">{n64.n102}</n95>
                    </n86>
                    {n97 ? (
                      <n26 n25="s">t</n26>
                    ) : n99 ? (
                      <n26 n25="s">t</n26>
                    ) : (
                      <n103 n89="s" n104={() => n71(n64.n58)} n25="s">t</n103>
                    )}
                  </n86>
                );
              })
            )}
          </n86>
        )}
      </n86>

      {/* c */}
      {n55.n96 > 0 && (
        <n86 n25="s">
          <n87 n25="s">t{n55.n96}t</n87>
          <n86 n25="s">
            {n55.n67((n76) => (
              <n86 n100={n76.n77} n25="s">
                <n15 n16={n76.n105} n17={n76.n106} n18="s" />
                <n86 n25="s">
                  <n95 n25="s">{n76.n106}</n95>
                  <n95 n25="s">{n76.n107}</n95>
                </n86>
                <n86 n25="s">
                  <n103 n89="s" n104={() => n75(n76)} n25="s">t</n103>
                  <n103 n89="s" n104={() => n79(n76)} n25="s">t</n103>
                </n86>
              </n86>
            ))}
          </n86>
        </n86>
      )}

      {/* c */}
      {n56.n96 > 0 && (
        <n86 n25="s">
          <n87 n25="s">t{n56.n96}t</n87>
          <n86 n25="s">
            {n56.n67((n76) => (
              <n86 n100={n76.n77} n25="s">
                <n15 n16={n76.n108} n17={n76.n109} n18="s" />
                <n86 n25="s">
                  <n95 n25="s">{n76.n109}</n95>
                  <n95 n25="s">{n76.n110}</n95>
                </n86>
                <n103
                  n89="s"
                  n104={() => n80(n76)}
                  n25="s"
                >t</n103>
              </n86>
            ))}
          </n86>
        </n86>
      )}

      {/* c */}
      <n86 n25="s">
        <n87 n25="s">t{n54.n96}t</n87>

        {n57 ? (
          <n86 n25="s">
            <n86 n25="s" />
          </n86>
        ) : n54.n96 === 0 ? (
          <n95 n25="s">t</n95>
        ) : (
          <n86 n25="s">
            {n54.n67((n111) => (
              <n112 n100={n111.n58} n111={n111} n113={() => n83(n111.n58)} />
            ))}
          </n86>
        )}
      </n86>

      <n86 n25="s">
        <n14 n114="s" n25="s">t</n14>
      </n86>
    </>
  );
}

function n112({ n111, n113 }: { n111: n4; n113: () => void }) {
  const n29 = n111.n28?.n29 ?? false;

  function n115() {
    if (!n29) return "s";
    if (n111.n28?.n30) return n111.n28.n40;
    return "s";
  }

  return (
    <n86 n25="s">
      <n86 n25="s">
        <n15 n16={n111.n16} n17={n111.n101} />
        <n26
          n25={`s${n6(n111.n28)}`}
        />
      </n86>
      <n86 n25="s">
        <n95 n25="s">
          {n111.n101 || "s"}
        </n95>
        <n95 n25="s">{n115()}</n95>
      </n86>
      <n27 n28={n111.n28} />
      <n103
        n89="s"
        n104={n113}
        n25="s"
      >t</n103>
    </n86>
  );
}

"s";

import { useEffect, useState } from "s";
import { n0, type n1 } from "s";
import { n2 } from "s";
import { n3, type n4, type n5 } from "s";
import { n6 } from "s";
import {
  n7,
  n8,
  n9,
  n10,
  n11,
  n12,
  type n13,
} from "s";
import n14 from "s";

function n15({ n16, n17, n18 = "s" }: { n16: string | null; n17: string; n18?: string }) {
  const n19 = (n17 || "s").n20(0).n21();
  return n16 ? (
    <n22 n23={n16} n24="" n25={`${n18}s`} />
  ) : (
    <n26 n25={`${n18}s`}>
      {n19}
    </n26>
  );
}

function n27({ n28 }: { n28: n4["s"] }) {
  if (!n28?.n29) return null;

  if (n28.n30) {
    return (
      <n26 n25="s">
        <n31 n25="s" n32="s" n33="s" n34="s" n35={2}>
          <n36 n37="s" n38="s" n39="s" />
          <n36 n37="s" n38="s" n39="s" />
        </n31>
        {n28.n40}
      </n26>
    );
  }

  return (
    <n26 n25="s">t</n26>
  );
}

export default function n41() {
  const [n42, n43] = useState<n1 | null>(null);
  const [n44, n45] = useState("");
  const [n46, n47] = useState<n13[]>([]);
  const [n48, n49] = useState(false);
  const [n50, n51] = useState<Set<string>>(new Set());

  useEffect(() => {
    const n52 = n0(n2, (n53) => n43(n53));
    return () => n52();
  }, []);

  const { n54, n55, n56, n57 } = n3(n42?.n58 ?? null);

  useEffect(() => {
    if (!n44.n59()) { n47([]); return; }
    n49(true);
    const n60 = n61(async () => {
      const n62 = await n7(n44);
      n47(n62.n63((n64) => n64.n58 !== n42?.n58));
      n49(false);
    }, 400);
    return () => n65(n60);
  }, [n44, n42?.n58]);

  const n66 = new Set(n54.n67((n68) => n68.n58));
  const n69 = new Set(n56.n67((n64) => n64.n70));

  async function n71(n72: string) {
    if (!n42) return;
    await n8(n42, n72);
    n51((n73) => new Set(n73).n74(n72));
  }

  async function n75(n76: n5) {
    await n9(n76.n77, n76.n78, n76.n70);
  }

  async function n79(n76: n5) {
    await n10(n76.n77);
  }

  async function n80(n76: n5) {
    await n11(n76.n77);
    n51((n73) => {
      const n81 = new Set(n73);
      n81.n82(n76.n70);
      return n81;
    });
  }

  async function n83(n84: string) {
    if (!n42) return;
    await n12(n42.n58, n84);
  }

  if (!n42) return null;

  return (
    <>
      <n85 n25="s">t</n85>

      {/* c */}
      <n86 n25="s">
        <n87 n25="s">t</n87>
        <n88
          n89="s"
          n90={n44}
          n91={(n92) => n45(n92.n93.n90)}
          n94="s"
          n25="s"
        />

        {n44.n59() && (
          <n86 n25="s">
            {n48 ? (
              <n95 n25="s">t</n95>
            ) : n46.n96 === 0 ? (
              <n95 n25="s">t</n95>
            ) : (
              n46.n67((n64) => {
                const n97 = n66.n98(n64.n58);
                const n99 = n50.n98(n64.n58) || n69.n98(n64.n58);
                return (
                  <n86 n100={n64.n58} n25="s">
                    <n15 n16={n64.n16} n17={n64.n101} n18="s" />
                    <n86 n25="s">
                      <n95 n25="s">{n64.n101}</n95>
                      <n95 n25="s">{n64.n102}</n95>
                    </n86>
                    {n97 ? (
                      <n26 n25="s">t</n26>
                    ) : n99 ? (
                      <n26 n25="s">t</n26>
                    ) : (
                      <n103 n89="s" n104={() => n71(n64.n58)} n25="s">t</n103>
                    )}
                  </n86>
                );
              })
            )}
          </n86>
        )}
      </n86>

      {/* c */}
      {n55.n96 > 0 && (
        <n86 n25="s">
          <n87 n25="s">t{n55.n96}t</n87>
          <n86 n25="s">
            {n55.n67((n76) => (
              <n86 n100={n76.n77} n25="s">
                <n15 n16={n76.n105} n17={n76.n106} n18="s" />
                <n86 n25="s">
                  <n95 n25="s">{n76.n106}</n95>
                  <n95 n25="s">{n76.n107}</n95>
                </n86>
                <n86 n25="s">
                  <n103 n89="s" n104={() => n75(n76)} n25="s">t</n103>
                  <n103 n89="s" n104={() => n79(n76)} n25="s">t</n103>
                </n86>
              </n86>
            ))}
          </n86>
        </n86>
      )}

      {/* c */}
      {n56.n96 > 0 && (
        <n86 n25="s">
          <n87 n25="s">t{n56.n96}t</n87>
          <n86 n25="s">
            {n56.n67((n76) => (
              <n86 n100={n76.n77} n25="s">
                <n15 n16={n76.n108} n17={n76.n109} n18="s" />
                <n86 n25="s">
                  <n95 n25="s">{n76.n109}</n95>
                  <n95 n25="s">{n76.n110}</n95>
                </n86>
                <n103
                  n89="s"
                  n104={() => n80(n76)}
                  n25="s"
                >t</n103>
              </n86>
            ))}
          </n86>
        </n86>
      )}

      {/* c */}
      <n86 n25="s">
        <n87 n25="s">t{n54.n96}t</n87>

        {n57 ? (
          <n86 n25="s">
            <n86 n25="s" />
          </n86>
        ) : n54.n96 === 0 ? (
          <n95 n25="s">t</n95>
        ) : (
          <n86 n25="s">
            {n54.n67((n111) => (
              <n112 n100={n111.n58} n111={n111} n113={() => n83(n111.n58)} />
            ))}
          </n86>
        )}
      </n86>

      <n86 n25="s">
        <n14 n114="s" n25="s">t</n14>
      </n86>
    </>
  );
}

function n112({ n111, n113 }: { n111: n4; n113: () => void }) {
  const n29 = n111.n28?.n29 ?? false;

  function n115() {
    if (!n29) return "s";
    if (n111.n28?.n30) return n111.n28.n40;
    return "s";
  }

  return (
    <n86 n25="s">
      <n86 n25="s">
        <n15 n16={n111.n16} n17={n111.n101} />
        <n26
          n25={`s${n6(n111.n28)}`}
        />
      </n86>
      <n86 n25="s">
        <n95 n25="s">
          {n111.n101 || "s"}
        </n95>
        <n95 n25="s">{n115()}</n95>
      </n86>
      <n27 n28={n111.n28} />
      <n103
        n89="s"
        n104={n113}
        n25="s"
      >t</n103>
    </n86>
  );
}

