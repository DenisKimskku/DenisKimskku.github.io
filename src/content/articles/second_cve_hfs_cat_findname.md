---
title: "My Second CVE: Out-of-Bounds Read in the macOS HFS+ Kernel Driver (CVE-2026-112475)"
date: "2026-12-02"
type: "Project"
description: "How an unbounded catalog key length in HFS+'s cat_findname() became CVE-2026-112475: a May 2026 patch guarded one of three identical expressions in the kernel, a crafted read-only disk image and a hard-link race reach another, and the kernel reads past a 520-byte record and panics."
tags: ["CVE", "Vulnerability Disclosure", "macOS", "Kernel Security", "Memory Safety", "Variant Analysis"]
---

# My Second CVE: Out-of-Bounds Read in the macOS HFS+ Kernel Driver (CVE-2026-112475)

On October 26, 2026, Apple released macOS Golden Gate 27.2, macOS Tahoe 26.7.2, and macOS Sequoia 15.8.2. Each release note lists three entries under HFS. One of them, [CVE-2026-112475](https://www.cve.org/CVERecord?id=CVE-2026-112475), is my second CVE: an out-of-bounds read in the HFS+ catalog code of the kernel, credited to me and four other reporters. I reported it to Apple Product Security on August 29, 2026.

My [first CVE](/writing/first_cve_intel_neural_compressor/) was a Python deserialization bug in an ML toolkit. This one is in a kernel file system driver, and it came from reading a patch rather than from fuzzing. In May 2026, Apple fixed CVE-2026-28925 in `core/hfs_catalog.c` by adding a range check to one function. The expression that check guards appears in two more functions in the same file, and neither was changed. This post covers the on-disk structure involved, the three call sites, how the unguarded one is reached from an unprivileged process through a read-only mount, and what happens when it is.

| | |
|---|---|
| **CVE** | CVE-2026-112475 |
| **Advisory** | Apple security content for [macOS Golden Gate 27.2](https://support.apple.com/en-us/149521), [macOS Tahoe 26.7.2](https://support.apple.com/en-us/149522), and [macOS Sequoia 15.8.2](https://support.apple.com/en-us/149523), all released 2026-10-26 |
| **Product** | macOS, HFS+ file system driver (`hfs.kext`) |
| **Component** | `cat_findname()` in `core/hfs_catalog.c`, reached from `hfs_vnop_getattr()` |
| **Weakness** | CWE-125: Out-of-bounds Read |
| **Score** | 5.5 Medium (`CVSS:3.1/AV:L/AC:L/PR:N/UI:R/S:U/C:N/I:N/A:H`, CISA ADP) |
| **Apple's wording** | Impact: "An app may be able to cause unexpected system termination." Description: "An out-of-bounds read was addressed with improved bounds checking." |
| **Confirmed vulnerable** | macOS 26.6.2, 26.7 RC 2, and 27.0 beta 7 (`hfs.kext` 715.160.9), by disassembly and by panic on 26.6.2 |
| **Fixed in** | macOS 27.2, 26.7.2, 15.8.2 |

---

## Background: thread records and catalog keys

HFS+ keeps every file and folder in one B-tree, the catalog. A file's main record is keyed by the ID of its parent folder plus its name. Going the other way, from a catalog node ID (CNID) back to a parent and a name, uses a second record type: the **thread record**, keyed by the CNID alone, whose payload is the parent ID and the name.

Names are `HFSUniStr255`: a 16-bit count followed by at most 255 UTF-16 code units. That maximum is part of the on-disk format and of the kernel's data structures:

```c
/* core/hfs_unistr.h and core/hfs_format.h */
struct HFSUniStr255 {
	u_int16_t	length;		/* number of unicode characters */
	u_int16_t	unicode[255];	/* unicode characters */
};

struct HFSPlusCatalogKey {
	u_int16_t		keyLength;	/* key length (in bytes) */
	u_int32_t		parentID;	/* parent folder ID */
	HFSUniStr255		nodeName;	/* catalog node name */
};						/* 518 bytes */

struct HFSPlusCatalogThread {
	int16_t 	recordType;	/* kHFSPlusFolderThreadRecord or kHFSPlusFileThreadRecord */
	int16_t 	reserved;	/* reserved - initialized as zero */
	u_int32_t 	parentID;	/* parent ID for this catalog node */
	HFSUniStr255 	nodeName;	/* name of this catalog node (variable length) */
};						/* 520 bytes */

enum {
	kHFSPlusCatalogKeyMaximumLength = sizeof(HFSPlusCatalogKey) - sizeof(u_int16_t),	/* 516 */
	kHFSPlusCatalogKeyMinimumLength = kHFSPlusCatalogKeyMaximumLength - sizeof(HFSUniStr255) + sizeof(u_int16_t),	/* 6 */
};
```

The two layouts line up on purpose. From its `reserved` field onward, a thread record has the same shape as a catalog key: two bytes, then `parentID`, then the name. So the kernel can turn a thread record into a key without copying it: write a `keyLength` over `reserved`, cast, done. The source calls this "turn thread record into a cnode key (in place)", and three functions do it.

`CatalogRecord` is a union of every record type, and the thread record is its largest member, so `hfs_malloc_type(CatalogRecord)` is a 520-byte allocation. Two bytes of `recordType`, then the 8 bytes of key header, put `nodeName.unicode` at byte 10. A legal 255-unit name is 510 bytes and ends exactly at byte 520. Anything longer leaves the object.

---

## Root cause

### 1. The May patch guarded one site

Apple publishes the driver's source at [apple-oss-distributions/hfs](https://github.com/apple-oss-distributions/hfs). Between the tags `hfs-715.100.10` and `hfs-715.120.4`, the only change to `core/hfs_catalog.c` is this hunk in `getkey()`:

```diff
 		keyp = (CatalogKey *)&recp->hfsPlusThread.reserved;
 		keyp->hfsPlus.keyLength = kHFSPlusCatalogKeyMinimumLength +
 		                          (keyp->hfsPlus.nodeName.length * 2);
-		bcopy(keyp, key, keyp->hfsPlus.keyLength + 2);
+		/*
+		 * Sanity-check the length. A thread record can't have an
+		 * empty name, so it should be greater than the minimum,
+		 * and of course it should be at most the maximum.
+		 */
+		if (keyp->hfsPlus.keyLength <= kHFSPlusCatalogKeyMinimumLength ||
+			keyp->hfsPlus.keyLength > kHFSPlusCatalogKeyMaximumLength) {
+			result = ERANGE;
+		} else {
+			bcopy(keyp, key, keyp->hfsPlus.keyLength + 2);
+		}
```

That is the fix for CVE-2026-28925, which shipped in [macOS Tahoe 26.5](https://support.apple.com/en-us/127115) on May 11, 2026. Apple described it as "a buffer overflow was addressed with improved bounds checking", with the impact "an app may be able to cause unexpected system termination or write kernel memory". The write is the `bcopy`: `key` is a caller-supplied `CatalogKey`, and a `keyLength` built from an oversized `nodeName.length` copies past its end.

`getkey()` is a static helper used by several other catalog operations, among them the hard-link code. The expression it now guards is not unique to it.

### 2. The same expression in `cat_findname()`

```c
/* core/hfs_catalog.c, hfs-715.120.4 */
int
cat_findname(struct hfsmount *hfsmp, cnid_t cnid, struct cat_desc *outdescp)
{
	...
	recp = hfs_malloc_type(CatalogRecord);                        /* 520 bytes */
	BDINIT(btdata, recp);

	result = BTSearchRecord(VTOF(hfsmp->hfs_catalog_vp), iterator, &btdata, NULL, NULL);
	if (result)
		goto exit;

	/* Turn thread record into a cnode key (in place). */
	switch (recp->recordType) {
		case kHFSPlusFolderThreadRecord:
			isdir = 1;
			/* fall through */
		case kHFSPlusFileThreadRecord:
			keyp = (CatalogKey *)&recp->hfsPlusThread.reserved;
			keyp->hfsPlus.keyLength = kHFSPlusCatalogKeyMinimumLength +
				(keyp->hfsPlus.nodeName.length * 2);              /* no bound */
			break;
		default:
			result = ENOENT;
			goto exit;
	}
	builddesc((HFSPlusCatalogKey *)keyp, cnid, 0, 0, isdir, outdescp);
```

`BTSearchRecord()` copies at most the 520 bytes of the record into `recp`; it clamps the copy to the caller's buffer, so the bytes of an oversized name beyond that point never leave the disk. `builddesc()` then converts the name to UTF-8:

```c
static int
builddesc(const HFSPlusCatalogKey *key, cnid_t cnid, u_int32_t hint, u_int32_t encoding,
	int isdir, struct cat_desc *descp)
{
	...
	/* guess a size... */
	bufsize = (3 * key->nodeName.length) + 1;
	...
	result = utf8_encodestr(key->nodeName.unicode,
			key->nodeName.length * sizeof(UniChar),
			nameptr, (size_t *)&utf8len,
			bufsize, ':', 0);
```

The output buffer is sized from `nodeName.length`, so the write side is fine. The input is `nodeName.length * 2` bytes starting ten bytes into a 520-byte object. For a legal name that is at most 510 bytes and ends at the end of the record. For `nodeName.length = 480` it is 960 bytes, and the last 450 of them belong to whatever the allocator placed next.

[![A 520-byte CatalogRecord allocation drawn to scale. Bytes 0 to 10 hold recordType, keyLength written over the reserved field, parentID and nodeName.length. Bytes 10 to 520 hold nodeName.unicode, which the legal maximum of 255 code units fills exactly. With nodeName.length set to 480, utf8_encodestr reads 960 bytes starting at byte 10, so the read runs to byte 970: 450 bytes outside the object, zero-filled in testing until it crosses into an unmapped page and the kernel faults.](/images/261202/fig2-record-layout.svg)](/images/261202/fig2-record-layout.svg)

*Figure 1. The 520-byte record, to scale. A legal name fills it exactly; a 480-unit name sends `utf8_encodestr()` 450 bytes past the end. The computed `keyLength` is 966 against a maximum of 516, which is what `getkey()` now rejects and `cat_findname()` never checks.*

### 3. Why the on-disk validator lets it through

Every B-tree node is byte-swapped and checked when it is read from disk, in `hfs_swap_BTNode()`. For a thread record the check is:

```c
/* core/hfs_endian.c:684, hfs_swap_HFSPlusBTInternalNode() */
/*
 * Make sure there is room for the name in the buffer.
 * Then swap the characters of the name itself.
 */
if ((char *) &srcRec->nodeName.unicode[srcRec->nodeName.length] > nextRecord) {
	...
	return fsBTInvalidNodeErr;
}
```

The bound is the next record in the node, not the 255-unit maximum of the type. In an 8 KB node a thread record can carry a name of 4,078 units and pass; 4,079 is rejected. A name of 480 units, with the following records and the free-space offset shifted to match, is a well-formed node as far as the parser is concerned. The 255 limit is enforced only by the functions that consume the name, and in May it was added to one of them.

### 4. A third site

`cat_idlookup()` does the same conversion and checks only for an empty name:

```c
/* core/hfs_catalog.c:651, cat_idlookup() */
	case kHFSPlusFileThreadRecord:
	case kHFSPlusFolderThreadRecord:
		keyp = (CatalogKey *)&recp->hfsPlusThread.reserved;

		/* check for NULL name */
		if (keyp->hfsPlus.nodeName.length == 0) {
			result = ENOENT;
			goto exit;
		}

		keyp->hfsPlus.keyLength = kHFSPlusCatalogKeyMinimumLength +
			(keyp->hfsPlus.nodeName.length * 2);
		break;
```

The oversized key then goes into `cat_lookupbykey()`. I did not build a trigger for this path; I reported it as a second occurrence of the same defect and asked that the fix cover both.

[![Three functions in core/hfs_catalog.c compute keyLength as kHFSPlusCatalogKeyMinimumLength plus nodeName.length times 2, where nodeName.length is a 16-bit field from the disk image with a legal maximum of 255. getkey() then bcopies the key into a caller-supplied CatalogKey and, since macOS 26.5 (CVE-2026-28925), returns ERANGE when keyLength exceeds 516. cat_findname() passes the key to builddesc, which calls utf8_encodestr to read length times 2 bytes from the 520-byte record, with no bound: that is CVE-2026-112475, fixed in macOS 27.2. cat_idlookup() passes the key to cat_lookupbykey and checks only that the length is not zero.](/images/261202/fig1-three-readers.svg)](/images/261202/fig1-three-readers.svg)

*Figure 2. One expression, three readers. The May patch bounded the write in `getkey()`. The read in `cat_findname()` and the lookup in `cat_idlookup()` kept trusting the disk.*

---

## Reaching `cat_findname()`

The function is not on the common path. Normal lookups go from parent and name to the file record, and the name of an open file is already in its in-memory descriptor. `cat_findname()` is called from `hfs_vnop_getattr()` for one case: a hard link whose name the driver is no longer sure about.

All hard links to a file share one in-memory cnode, and the cnode's descriptor, including `c_cnid`, reflects whichever link went through lookup most recently. A `getattrlist()` that asks for `ATTR_CMN_NAME` must return the name of the link it was called on, so the driver compares the link ID it is answering for, `va_linkid`, against the cnode's current `c_cnid`:

```c
/* core/hfs_vnops.c:1206, hfs_vnop_getattr() */
if ((cp->c_flag & C_HARDLINK) &&
		((cp->c_desc.cd_namelen == 0) || (vap->va_linkid != cp->c_cnid))) {
	...
	if (nextlinkid){
		lockflags = hfs_systemfile_lock(hfsmp, SFL_CATALOG, HFS_SHARED_LOCK);
		error = cat_findname(hfsmp, nextlinkid, &linkdesc);
```

The comment above it spells out why: "If there are competing lookups for hardlinks that point to the same inode, one (or more) getattrlists could be vended incorrect name information." When the IDs disagree, the driver goes back to the catalog and reads that link's thread record. That record is the one the image controls.

In a single thread, `va_linkid` equals `c_cnid` and the branch never runs. The trigger therefore runs two threads against the mounted image: one calls `getattrlist()` with `ATTR_CMN_NAME` on the hard link in a loop, the other looks up the second link to the same file in a loop. Each time the second thread's lookup lands between the first thread's two reads of the cnode, the comparison fails and `cat_findname()` parses the patched record. In a VM the panic arrived within about two minutes. Plain `fsgetpath(2)` and a single-threaded `getattrlist()` do not reach this code.

What the victim has to do is mount the volume. `hdiutil attach -readonly` needs no privileges. DiskArbitration runs `fsck_hfs -q` first, but a volume whose header says it was unmounted cleanly and has no journal returns before the catalog B-tree is opened, so nothing between the image and the kernel ever looks at the thread record.

[![Steps from a crafted HFS+ image to a kernel panic. The attacker patches one hard link's thread record to nodeName.length 480, keeps the node valid, and flags the volume clean with no journal. Across the trust boundary, the victim attaches it read-only with hdiutil without privileges; fsck_hfs -q sees the clean flag and returns before opening the catalog. hfs_swap_BTNode bounds the name against the 8 KB node rather than the 255-unit maximum and accepts it. A getattrlist for ATTR_CMN_NAME on the link races a lookup of the other link; both share one cnode, so va_linkid differs from c_cnid and hfs_vnop_getattr calls cat_findname, which computes an unbounded keyLength. builddesc then calls utf8_encodestr, which reads 960 bytes from the 520-byte record until it reaches an unmapped page and the kernel panics.](/images/261202/fig3-path.svg)](/images/261202/fig3-path.svg)

*Figure 3. From the image to the panic. Red rows are where a check could have stopped it and did not.*

---

## What the bug does

Before it faults, the path returns the out-of-bounds bytes to userspace as part of the name. I built a control image whose thread record carries a legal 255-unit name and compared it with twelve crafted images:

| `nodeName.length` | bytes of name returned |
|---|---|
| 255 (control, legal maximum) | 255 |
| 256 | 258 |
| 272 | 306 |
| 320 | 450 |
| 448 | 834 |
| 512 | 1023 (capped by `MAXPATHLEN`) |

The returned name shows what was read. Because `BTSearchRecord()` clamped the copy at 520 bytes, none of it is the image's own data: it is whatever the allocator placed after the record. `utf8_encodestr()` does not stop at a zero code unit; it encodes U+0000 as U+2400, the three bytes `e2 90 80`, which is why 256 units come back as 258 bytes rather than 256. Every out-of-bounds byte I recovered was zero, in every run. The memory after the record was zero-filled, so this is a memory-safety defect and a denial of service, not an information disclosure. That is the reasoning behind `C:N` in the score; `A:H` is the panic.

The panic itself:

```
panic(cpu 3): Kernel data abort.
  esr 0x96000007 (translation fault)   far 0xfffffe2fa8d64000   x19 == far

Kernel Extensions in backtrace:
  com.apple.filesystems.hfs.kext(715.160.9)

  hfs_vnop_getattr + 0x918     core/hfs_vnops.c:1230
  cat_findname     + 0x134     core/hfs_catalog.c:612
  builddesc        + 0xc4      core/hfs_catalog.c:3809
  utf8_encodestr   + 0xe0      ldrh w10, [x19], #2      <- faulting instruction
```

The fault address is page-aligned and equals `x19`, the source pointer that `utf8_encodestr()` advances two bytes at a time. The read walked off the end of the record, through its zero-filled neighbours, and into an unmapped page.

---

## Threat model

- **The attacker** supplies an HFS+ volume. HFS+ is still mounted by default on every supported macOS, and volumes arrive from outside all the time: a downloaded `.dmg`, a USB stick, an image an application attaches.
- **The victim** mounts it. No privileges, no mount options, and no write access are needed. The bug is on a read path, so `-readonly` is enough.
- **Code on the victim's machine** then has to win the race. In my testing that took a purpose-built two-thread trigger, which matches Apple's "an app may be able to" wording and the local attack vector with user interaction in the score. The result is a local, unprivileged denial of service: an app that can get a volume mounted can panic the machine at will. I did not test whether ordinary activity on a freshly mounted volume, such as Finder or Spotlight walking it, hits the race on its own.

---

## What changed

Apple's note says the issue "was addressed with improved bounds checking" in macOS 27.2, 26.7.2, and 15.8.2. As of this writing the newest tag in the open-source repository is still `hfs-715.120.4`, the 26.5 source, so I cannot show the patched function here, and the 26.6.2 and 26.7 kexts I disassembled (715.160.9) were unguarded.

The fix I suggested in the report had two parts:

1. Apply the range check that `getkey()` already carries at both other sites, `cat_findname()` and `cat_idlookup()`.
2. Bound `nodeName.length` against `kHFSPlusCatalogKeyMaximumLength` in the thread-record branch of `hfs_swap_HFSPlusBTInternalNode()`, where the record is first read from disk. That closes the class for every present and future consumer at once, instead of one function at a time.

Apple credits five parties on CVE-2026-112475, so I was not the only person who read the May diff. Variant analysis of a public patch is the kind of work that collides.

---

## Timeline

| Date | Event |
|---|---|
| 2026-05-11 | macOS 26.5 ships CVE-2026-28925; `getkey()` gains the range check |
| August 2026 | Found the unguarded siblings while reading the diff; built the image, the control, and the race trigger; confirmed by disassembly on 26.6.2, 26.7 RC 2, and 27.0 beta 7 |
| 2026-08-29 | Reported to Apple Product Security with the image, trigger, panic report, and disassembly |
| 2026-10-26 | Fixed in macOS 27.2, 26.7.2, and 15.8.2; CVE-2026-112475 published |
| 2026-12-02 | This write-up |

---

## Takeaways

- **Read a patch for its siblings.** The expression `kHFSPlusCatalogKeyMinimumLength + (nodeName.length * 2)` appears three times in one file. A fix that lands in one of them is a map to the other two, and the map was public for three months.
- **Enforce the type's invariant where the data enters.** `hfs_swap_BTNode()` checks that a name fits in its node, which is a property of the container. "At most 255 units" is a property of the type, and nothing checked it until a consumer did. Validating at the parser protects every consumer, including the ones written later.
- **Both of my CVEs are the same story.** In the [first](/writing/first_cve_intel_neural_compressor/), PyTorch had `weights_only` and the forked loader did not. Here, `getkey()` had the range check and `cat_findname()` did not. In both cases the check existed. It was just not where the data went.

---

## Recommendations

- **Update** to macOS 27.2, 26.7.2, or 15.8.2 or later.
- **Treat disk images and removable volumes as untrusted input**, the same way you treat documents. Mounting is parsing, and a read-only mount parses just as much as a writable one.
- **If you maintain a parser**, when you add a bounds check, grep for the expression you bounded.

---

## Acknowledgments

Thanks to Apple Product Security for triaging and coordinating the fix, and to the other reporters credited on the same CVE.

---

## References

- **Advisories:** Apple, About the security content of [macOS Golden Gate 27.2](https://support.apple.com/en-us/149521), [macOS Tahoe 26.7.2](https://support.apple.com/en-us/149522), [macOS Sequoia 15.8.2](https://support.apple.com/en-us/149523) (October 26, 2026); [macOS Tahoe 26.5](https://support.apple.com/en-us/127115) (May 11, 2026, CVE-2026-28925)
- **CVE records:** [CVE-2026-112475](https://www.cve.org/CVERecord?id=CVE-2026-112475) ([NVD](https://nvd.nist.gov/vuln/detail/CVE-2026-112475)), [CVE-2026-28925](https://www.cve.org/CVERecord?id=CVE-2026-28925)
- **Source:** [apple-oss-distributions/hfs](https://github.com/apple-oss-distributions/hfs), tags `hfs-715.100.10` and `hfs-715.120.4`: `core/hfs_catalog.c` (`getkey`, `cat_findname`, `cat_idlookup`, `builddesc`), `core/hfs_endian.c` (`hfs_swap_HFSPlusBTInternalNode`), `core/hfs_vnops.c` (`hfs_vnop_getattr`), `core/hfs_format.h`
- **Background:** [My First CVE: Unsafe Deserialization in Intel Neural Compressor](/writing/first_cve_intel_neural_compressor/)
