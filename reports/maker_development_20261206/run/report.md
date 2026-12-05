# Training-window quote-age frontier

**NO_RECIPE_SELECTED**

Retrospective mechanical development on original training timestamps only. Integrity verification reads complete archives; calculations use timing-only admissions before training end. Coverage targets illustrate availability trade-offs, not acceptance SLAs, economically optimal quote ages or predictive value. Evaluation calendars and previously published results are unchanged. No new policy is selected, advanced or deployed.

| Session | Planned training times | Pass current 20 ms gate | Irreducibly missing |
|---|---:|---:|---:|
| 2026-12-02 | 180 | 11 | 0 |
| 2026-12-03 | 180 | 17 | 0 |
| 2026-12-04 | 180 | 69 | 0 |

| Session | Illustrative coverage target | Minimum receipt-age budget (ms) | Covered timestamps at budget | Same quote at both boundaries: local / leader |
|---|---:|---:|---:|---:|
| 2026-12-02 | 50% | 55.155 | 90 | 0 / 0 |
| 2026-12-02 | 75% | 95.153 | 135 | 0 / 0 |
| 2026-12-02 | 90% | 185.290 | 162 | 17 / 5 |
| 2026-12-02 | 95% | 235.147 | 171 | 20 / 6 |
| 2026-12-02 | 99% | 475.188 | 179 | 22 / 7 |
| 2026-12-02 | 100% | 725.156 | 180 | 23 / 7 |
| 2026-12-03 | 50% | 51.292 | 90 | 0 / 0 |
| 2026-12-03 | 75% | 101.322 | 135 | 3 / 0 |
| 2026-12-03 | 90% | 166.754 | 162 | 12 / 8 |
| 2026-12-03 | 95% | 200.967 | 171 | 15 / 10 |
| 2026-12-03 | 99% | 330.470 | 179 | 20 / 11 |
| 2026-12-03 | 100% | 372.360 | 180 | 20 / 11 |
| 2026-12-04 | 50% | 28.479 | 90 | 0 / 0 |
| 2026-12-04 | 75% | 41.861 | 135 | 0 / 0 |
| 2026-12-04 | 90% | 71.301 | 162 | 0 / 0 |
| 2026-12-04 | 95% | 101.437 | 171 | 1 / 0 |
| 2026-12-04 | 99% | 239.616 | 179 | 3 / 0 |
| 2026-12-04 | 100% | 261.274 | 180 | 3 / 0 |

Budgets use the full planned timestamp denominator, not a filtered subset. Displayed milliseconds are rounded; exact nanoseconds determine coverage. Same-quote counts identify exact reused source quotes, which make that venue's return feature zero by construction; counts can overlap. A larger age budget does not establish informative or executable quotes.

```json
{
  "data_previously_inspected": true,
  "deployment_authorized": false,
  "economic_result": null,
  "economic_value_established": false,
  "formal_conclusion_authorized": false,
  "heldout_evaluation_performed": false,
  "independent_replication_increment": 0,
  "models_fitted": false,
  "new_observations_acquired": 0,
  "orders_submitted": 0,
  "parent_readiness_decision": "BLOCKED_FEATURE_COVERAGE",
  "policy_recipe_unchanged": true,
  "reference_recipe": {
    "cancel_threshold_bps": "1",
    "leader_gap_weight": "0.5",
    "max_quote_age_ms": 20,
    "receipt_guard_ms": 50,
    "status": "REFERENCE_RULE_NOT_REGISTERED",
    "window_ms": 100
  },
  "scope": "Retrospective mechanical development on original training timestamps only. Integrity verification reads complete archives; calculations use timing-only admissions before training end. Coverage targets illustrate availability trade-offs, not acceptance SLAs, economically optimal quote ages or predictive value. Evaluation calendars and previously published results are unchanged. No new policy is selected, advanced or deployed.",
  "selected_recipe": null,
  "selection_status": "NO_RECIPE_SELECTED",
  "sessions": {
    "2026-12-02": {
      "archive": {
        "archive_sha256": "469f674c7bae53ac41c5a151ed38117d91018d02bcdfbecb55277b061d1bf8ba",
        "release_tag": "qualification-cloud-forecast-replication-20261202",
        "verified_members": 72
      },
      "evaluation_calendar_not_scored": {
        "end_ms": 16933000,
        "grid_ms": 1000,
        "start_ms": 16803000
      },
      "recording": {
        "activity_only": false,
        "availability_clock": "Recorded single-writer start, conservatively after callback receipt and enqueue; never sorted or substituted into the original tape.",
        "capture_faults": [],
        "counts": {
          "binance_bbo": 139818,
          "control_notices": 1,
          "okx_bbo": 9311,
          "raw_records": 149132
        },
        "end_ns": 16961611185418,
        "independent_utc_accuracy_verified": false,
        "metadata_file_sha256": {
          "binance-after.json": "633230ac27c3a52c3ff91e218eb2a8596286af7f12667bf97feb86c357153272",
          "binance-before.json": "96e80f9d864cd84928b376d08e2cb97c02b52cab2736db36d8ba9204f8c387c2",
          "okx-after.json": "a7ce0fa2a7bace6b21afa14ad73e3a9e159592985c11e42afb9476166294e271",
          "okx-before.json": "d5f64c5703344601efb07e02063165e5493cb2226e3f6a99856602b0533a1041"
        },
        "segment_sha256": {
          "20261202T101333-d0260fddaaa64c7eb08b4674134a19b3.jsonl.gz": "fd2349057eca95d2a8f59f6ddd7c4bf8bc7b6d45a74e05ac5dffcd80bb63eeef",
          "20261202T101403-6d378224a50a47c5b5f95c0d487ad1c1.jsonl.gz": "c43f58ab8ace8d9d7695ae41ce57e7361ac083257e9e84d881b080dfe5d33c88",
          "20261202T101433-b1963b713f5240c993cd6b2bcf2d7fa9.jsonl.gz": "49d8abe7eed89cb0186aaddeb06cca3f311f0b38f84dec2f01ac57f6f6316918",
          "20261202T101503-d0866de9b0754b1aa65f4841c62f84c2.jsonl.gz": "6158c9d5e1c1efd783a514297329041264580f246320f11b810b007925ace096",
          "20261202T101533-585d487ca9d14302989daa00c8bee68c.jsonl.gz": "8790616beca2a8b6e0d31f60e2a3abde95996652c6c4830c56b8a3314f626619",
          "20261202T101603-13021e62e44b4a2597a50d0f207296d9.jsonl.gz": "e42ee4ea6486df9e667295c21f0ed62dd04ea0c52185d609c5efb8f3e3b395a1",
          "20261202T101633-8a8da57bd152408aa12601ec7ec582ac.jsonl.gz": "ff53c963c26df46e130c196909985023f468bf757a369ceae8bde90550d96ed7",
          "20261202T101703-7b553c80fb804ed0962f2ffb6827cc51.jsonl.gz": "e0f9fe5779054a06630ea908e4ad5d5c3a8488ebd7a3015dd3ea10deb9e47300",
          "20261202T101733-b1c3708d46b944a58de17016cbe56b23.jsonl.gz": "a327d668a0a20b91c97b74736e193529a0c316062e8a74b38255f045068f30af",
          "20261202T101803-e16230d227654d30acb14914896f7737.jsonl.gz": "b7e95a7e85d1d3732effb1b644b8fb5c8609fb516f747055a3e3ebeb6a416dda",
          "20261202T101833-61d8a0dec17046bcb4e1e19aabf51f2d.jsonl.gz": "693a00d6071adffadcefa389b201527f3885395ec21a39ff375895a04aec63d1",
          "20261202T101903-8d31b680a55c424d91a2f0843c7e80bb.jsonl.gz": "8a0a292acbed0906aa35ffed915ea0213d6c45159c9be4e8c12a61a3e9aa628f"
        },
        "selected_capture_session": "52e63d35160b411bac543bddeb3fb7de",
        "selection": "First capture session, irrespective of outcomes",
        "start_ns": 16602156916823,
        "utc_minus_monotonic_ns": 1796189811277079601
      },
      "summary": {
        "frontier": [
          {
            "covered_at_budget": 90,
            "minimum_receipt_age_ns": 55155191,
            "required_timestamps": 90,
            "same_quote_timestamps": {
              "leader": 0,
              "local": 0
            },
            "target_pct": 50
          },
          {
            "covered_at_budget": 135,
            "minimum_receipt_age_ns": 95153311,
            "required_timestamps": 135,
            "same_quote_timestamps": {
              "leader": 0,
              "local": 0
            },
            "target_pct": 75
          },
          {
            "covered_at_budget": 162,
            "minimum_receipt_age_ns": 185289684,
            "required_timestamps": 162,
            "same_quote_timestamps": {
              "leader": 5,
              "local": 17
            },
            "target_pct": 90
          },
          {
            "covered_at_budget": 171,
            "minimum_receipt_age_ns": 235146843,
            "required_timestamps": 171,
            "same_quote_timestamps": {
              "leader": 6,
              "local": 20
            },
            "target_pct": 95
          },
          {
            "covered_at_budget": 179,
            "minimum_receipt_age_ns": 475187891,
            "required_timestamps": 179,
            "same_quote_timestamps": {
              "leader": 7,
              "local": 22
            },
            "target_pct": 99
          },
          {
            "covered_at_budget": 180,
            "minimum_receipt_age_ns": 725156101,
            "required_timestamps": 180,
            "same_quote_timestamps": {
              "leader": 7,
              "local": 23
            },
            "target_pct": 100
          }
        ],
        "irreducible_missing_timestamps": 0,
        "planned_timestamps": 180,
        "reference_age_ns": 20000000,
        "reference_covered_timestamps": 11,
        "structurally_available_timestamps": 180
      },
      "timing_extents": {
        "leader": {
          "first": 16602162675431,
          "last": 16792993465828,
          "retained_quotes": 76271
        },
        "local": {
          "first": 16602706031169,
          "last": 16792935327133,
          "retained_quotes": 4991
        }
      },
      "training_calendar": {
        "end_ms": 16793000,
        "grid_ms": 1000,
        "start_ms": 16613000
      }
    },
    "2026-12-03": {
      "archive": {
        "archive_sha256": "0e5e75c0a0be0b7411f0d11453f277a1a35802f133b6a28b7006a54034979e40",
        "release_tag": "qualification-cloud-forecast-replication-20261203",
        "verified_members": 72
      },
      "evaluation_calendar_not_scored": {
        "end_ms": 365000,
        "grid_ms": 1000,
        "start_ms": 235000
      },
      "recording": {
        "activity_only": false,
        "availability_clock": "Recorded single-writer start, conservatively after callback receipt and enqueue; never sorted or substituted into the original tape.",
        "capture_faults": [],
        "counts": {
          "binance_bbo": 138129,
          "control_notices": 1,
          "okx_bbo": 11272,
          "raw_records": 149404
        },
        "end_ns": 394173934666,
        "independent_utc_accuracy_verified": false,
        "metadata_file_sha256": {
          "binance-after.json": "511b69ae1c7f5a57fa68421190c72c4583a60b53be39b80ff6e57ab309d56476",
          "binance-before.json": "3a2437087da169e3938f7f4829bd5e9f49dfcf0b996af45bfa78388c25f75ebd",
          "okx-after.json": "732d973ee7b0a34ecf802d354e9e50e2785443c39ed5f50f51ba5a72b30e19bc",
          "okx-before.json": "3ebb892b530fc244457d363613535af364bfd00c4c5496d1c56aadd52b220386"
        },
        "segment_sha256": {
          "20261203T012249-7494e583e37145c2bbb9d91168cc1a13.jsonl.gz": "e78222c00638716a1c94dd0ff0a4b907589c9197bca69266ad2681a8b54e4bbf",
          "20261203T012319-e8acf5099ae2472983466d98e6c7223f.jsonl.gz": "f97c9fdfb60be9d684266748a5bf5f13876716b74a6aa2bda775d3de7ac12a99",
          "20261203T012349-0b6613b0ea9e46cbabd7a1feda8f3941.jsonl.gz": "beabb8b126134b9f24094be60a74c7d78a1aa7a4ab73488d87ff1a37cdb91565",
          "20261203T012419-b4026f7eeb7449b2ae6acf814c669ad7.jsonl.gz": "e33b5bddf9c3ce77acaf0a28639d9f9e74aa3332c20c59cc0fb0c7f57c326eca",
          "20261203T012449-809ce5f869204e399b017aca9cef490d.jsonl.gz": "c30f3498aab960fce78c4257d21734ffd468ef5a0eea5cdde2f056ed91a59d53",
          "20261203T012519-30c7e1b32f0c4f00adc500d12ff18e35.jsonl.gz": "fb814e2ec226968f16184e750a978428fb86097ce887fe0aed30944ba4404c96",
          "20261203T012549-3de41392625d421d884f3b5d5296f043.jsonl.gz": "598de00244eb646b16935480019ed162536b6a4d8f025d2bf227c9c69c389e40",
          "20261203T012619-7482a60bd23046f3a955d609320eb856.jsonl.gz": "582867fcb7c30c5c8baf18f21b8145cbecc749329027582a8a1edfd15a082e43",
          "20261203T012649-7c3f13df5df94385a09e09e66bdf55de.jsonl.gz": "ebb2749c09afb6daab201b07750b611b885ce458e705f3ba611ee3cac261eca8",
          "20261203T012719-9a0ef83ed675468194a02cbeb943618b.jsonl.gz": "2f835f1d54b740a675c7ef7ca64467eb91a2ec9871bc74038077fc8edaf56521",
          "20261203T012749-a81c4b3c2d3c4cae90bf5cc7b7802744.jsonl.gz": "456dcfc096e7400ffdc6b8fc2f126d4b6cd3213130b2bb073fda10d15753edba",
          "20261203T012819-1d0c312addd34be7b49bedae7f13b952.jsonl.gz": "77163c6a8513a5860da661a72b2b1621f07a3f965bf115bea20366c5dfe25493"
        },
        "selected_capture_session": "9e41d853058044508a072e13db6c4c3d",
        "selection": "First capture session, irrespective of outcomes",
        "start_ns": 34666532913,
        "utc_minus_monotonic_ns": 1796260934959801145
      },
      "summary": {
        "frontier": [
          {
            "covered_at_budget": 90,
            "minimum_receipt_age_ns": 51292401,
            "required_timestamps": 90,
            "same_quote_timestamps": {
              "leader": 0,
              "local": 0
            },
            "target_pct": 50
          },
          {
            "covered_at_budget": 135,
            "minimum_receipt_age_ns": 101322159,
            "required_timestamps": 135,
            "same_quote_timestamps": {
              "leader": 0,
              "local": 3
            },
            "target_pct": 75
          },
          {
            "covered_at_budget": 162,
            "minimum_receipt_age_ns": 166754044,
            "required_timestamps": 162,
            "same_quote_timestamps": {
              "leader": 8,
              "local": 12
            },
            "target_pct": 90
          },
          {
            "covered_at_budget": 171,
            "minimum_receipt_age_ns": 200967459,
            "required_timestamps": 171,
            "same_quote_timestamps": {
              "leader": 10,
              "local": 15
            },
            "target_pct": 95
          },
          {
            "covered_at_budget": 179,
            "minimum_receipt_age_ns": 330470344,
            "required_timestamps": 179,
            "same_quote_timestamps": {
              "leader": 11,
              "local": 20
            },
            "target_pct": 99
          },
          {
            "covered_at_budget": 180,
            "minimum_receipt_age_ns": 372359911,
            "required_timestamps": 180,
            "same_quote_timestamps": {
              "leader": 11,
              "local": 20
            },
            "target_pct": 100
          }
        ],
        "irreducible_missing_timestamps": 0,
        "planned_timestamps": 180,
        "reference_age_ns": 20000000,
        "reference_covered_timestamps": 17,
        "structurally_available_timestamps": 180
      },
      "timing_extents": {
        "leader": {
          "first": 34696055945,
          "last": 224913286867,
          "retained_quotes": 61445
        },
        "local": {
          "first": 35221593117,
          "last": 224998976945,
          "retained_quotes": 5899
        }
      },
      "training_calendar": {
        "end_ms": 225000,
        "grid_ms": 1000,
        "start_ms": 45000
      }
    },
    "2026-12-04": {
      "archive": {
        "archive_sha256": "f16485183ae27e91f3fd55e2717b947ab131e3cfc1b5be68d5b88e36fdb7e175",
        "release_tag": "qualification-cloud-forecast-replication-20261204",
        "verified_members": 72
      },
      "evaluation_calendar_not_scored": {
        "end_ms": 447000,
        "grid_ms": 1000,
        "start_ms": 317000
      },
      "recording": {
        "activity_only": false,
        "availability_clock": "Recorded single-writer start, conservatively after callback receipt and enqueue; never sorted or substituted into the original tape.",
        "capture_faults": [],
        "counts": {
          "binance_bbo": 322055,
          "control_notices": 1,
          "okx_bbo": 17688,
          "raw_records": 339746
        },
        "end_ns": 475538856225,
        "independent_utc_accuracy_verified": false,
        "metadata_file_sha256": {
          "binance-after.json": "5b9d97a4939053cfaa849780e2a046962ae95281fb4f07b07b46719725524f23",
          "binance-before.json": "3363a257c5e4458c3748486719bac94c6c8dba3cf1f8e8cef0fe670c814465a3",
          "okx-after.json": "01031326cbaae98e368baff926f5a9e85e1a22b83a601c6a37594852a4dfce5b",
          "okx-before.json": "39139d46910f1c423f333babc69d92bef34aeef4adbfa92db7882ae47eccf159"
        },
        "segment_sha256": {
          "20261204T020740-164702360d7142e4a449fd344fe9e6e6.jsonl.gz": "23d7e9aea6928cf80edbac532b215d88df98c941bc45b517851568b9bde802e4",
          "20261204T020810-c2efb5d4ddf84e41a1d2df2f269d8835.jsonl.gz": "806560fb06130025f6442c633fcf9eb249c430b1460c3560a2a0c6f6c9d8eed4",
          "20261204T020840-d5598b65a2ad47b4b50089928e1bfa30.jsonl.gz": "5d6d1332d8f77316ee5aeefc34afe2b57bed7d69f55244c0a2e8b250b2fd819b",
          "20261204T020910-8c38f99e25554f7ba922f1b1edc60ba6.jsonl.gz": "635f1619c2204a26ec85335442196c5b1e65248c66d18f4742a00b369dfbbdd6",
          "20261204T020940-a119736770d144b9a112d6bf6fe20514.jsonl.gz": "74b53733d709655aa45d165b6bdc83898cf651b130b8a7fe571f22a2fdbd9cd6",
          "20261204T021010-87e4f16417d64b50b03ff3180a90406f.jsonl.gz": "e47b03038ae9b34b2e53e9ea308fbcccfbf4bb9e4f99f8cba35800ed8bc2488b",
          "20261204T021040-50cb1dfea7074b218f0315f7ad49b7f3.jsonl.gz": "cc5fbe59bcf97ff5efcb9dff5cc06026f0bf2b502909bbb490fa0df9bf1240c4",
          "20261204T021110-1b9d74637724487c934fb95eb0522f41.jsonl.gz": "f8c0ef23bd704a05f1cff54ac113913a394eecaacdac62f09f3931d549b53eaa",
          "20261204T021140-b7ceb7322b7242ebbf82476647d3911f.jsonl.gz": "20fe8a756fa99fd6cd296aa887eac14f5f60b9ca425c6d2f67f4584bf6f06c07",
          "20261204T021210-6ffd6c4fafe244a5b08dfa606930eac5.jsonl.gz": "6776f3fa2267683fc878c71a132bfe2565e7e49d0ac9e8808f549100c4ff655a",
          "20261204T021240-25e043ff6e664594ad456a3ed38e135d.jsonl.gz": "1a7b7da8b1c4237399969145bb310fff5d45687e02a3f255602e2947d7af7bab",
          "20261204T021310-04c41d872c4845a486d915b4a903cf27.jsonl.gz": "add5eb0df3fb5aa87dc5efa6c600ea204395cb7822cfb01385ed34e1985d356b"
        },
        "selected_capture_session": "36a500b49e744d078ea6c27975bce354",
        "selection": "First capture session, irrespective of outcomes",
        "start_ns": 116283589334,
        "utc_minus_monotonic_ns": 1796349944260492938
      },
      "summary": {
        "frontier": [
          {
            "covered_at_budget": 90,
            "minimum_receipt_age_ns": 28478856,
            "required_timestamps": 90,
            "same_quote_timestamps": {
              "leader": 0,
              "local": 0
            },
            "target_pct": 50
          },
          {
            "covered_at_budget": 135,
            "minimum_receipt_age_ns": 41860626,
            "required_timestamps": 135,
            "same_quote_timestamps": {
              "leader": 0,
              "local": 0
            },
            "target_pct": 75
          },
          {
            "covered_at_budget": 162,
            "minimum_receipt_age_ns": 71301147,
            "required_timestamps": 162,
            "same_quote_timestamps": {
              "leader": 0,
              "local": 0
            },
            "target_pct": 90
          },
          {
            "covered_at_budget": 171,
            "minimum_receipt_age_ns": 101437100,
            "required_timestamps": 171,
            "same_quote_timestamps": {
              "leader": 0,
              "local": 1
            },
            "target_pct": 95
          },
          {
            "covered_at_budget": 179,
            "minimum_receipt_age_ns": 239616413,
            "required_timestamps": 179,
            "same_quote_timestamps": {
              "leader": 0,
              "local": 3
            },
            "target_pct": 99
          },
          {
            "covered_at_budget": 180,
            "minimum_receipt_age_ns": 261273784,
            "required_timestamps": 180,
            "same_quote_timestamps": {
              "leader": 0,
              "local": 3
            },
            "target_pct": 100
          }
        ],
        "irreducible_missing_timestamps": 0,
        "planned_timestamps": 180,
        "reference_age_ns": 20000000,
        "reference_covered_timestamps": 69,
        "structurally_available_timestamps": 180
      },
      "timing_extents": {
        "leader": {
          "first": 116284267539,
          "last": 306953763611,
          "retained_quotes": 157585
        },
        "local": {
          "first": 116631796652,
          "last": 306999789099,
          "retained_quotes": 8658
        }
      },
      "training_calendar": {
        "end_ms": 307000,
        "grid_ms": 1000,
        "start_ms": 127000
      }
    }
  },
  "statistical_inference_performed": false,
  "status": "TRAINING_TIMING_FRONTIER_ONLY"
}
```
