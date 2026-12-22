const DATA = {
 "cases": [
  {
   "label": "Simple question",
   "prompt": "Who wrote Emma?",
   "runs": {
    "normal": {
     "model": "claude-haiku-5-5",
     "reason": "question goes to claude-haiku-5-5",
     "cost": 3.03e-05,
     "baseline": 0.001212,
     "attempts": [
      {
       "model": "claude-haiku-5-5",
       "ok": true,
       "cost": 3.03e-05
      }
     ]
    },
    "outage": {
     "model": "gpt-6-luna",
     "reason": "question goes to claude-haiku-5-5; claude-haiku-5-5 was unavailable, so gpt-6-luna answered",
     "cost": 7.98e-05,
     "baseline": 0.003192,
     "attempts": [
      {
       "model": "claude-haiku-5-5",
       "ok": false,
       "cost": 0
      },
      {
       "model": "claude-haiku-5-5",
       "ok": false,
       "cost": 0
      },
      {
       "model": "gpt-6-luna",
       "ok": true,
       "cost": 7.98e-05
      }
     ]
    },
    "budget": {
     "model": "claude-haiku-5-5",
     "reason": "question goes to claude-haiku-5-5",
     "cost": 3.03e-05,
     "baseline": 0.001212,
     "attempts": [
      {
       "model": "claude-haiku-5-5",
       "ok": true,
       "cost": 3.03e-05
      }
     ]
    }
   }
  },
  {
   "label": "Coding task",
   "prompt": "Write a Python function that merges two sorted lists.",
   "runs": {
    "normal": {
     "model": "claude-opus-5-6",
     "reason": "code goes to claude-opus-5-6",
     "cost": 0.002212,
     "baseline": 0.002212,
     "attempts": [
      {
       "model": "claude-opus-5-6",
       "ok": true,
       "cost": 0.002212
      }
     ]
    },
    "outage": {
     "model": "gpt-6.3-astra",
     "reason": "code goes to claude-opus-5-6; claude-opus-5-6 was unavailable, so gpt-6.3-astra answered",
     "cost": 0.004664,
     "baseline": 0.002332,
     "attempts": [
      {
       "model": "claude-opus-5-6",
       "ok": false,
       "cost": 0
      },
      {
       "model": "claude-opus-5-6",
       "ok": false,
       "cost": 0
      },
      {
       "model": "gpt-6.3-astra",
       "ok": true,
       "cost": 0.004664
      }
     ]
    },
    "budget": {
     "model": "claude-haiku-5-5",
     "reason": "over the daily budget, so the cheapest model",
     "cost": 0.0001098,
     "baseline": 0.004392,
     "attempts": [
      {
       "model": "claude-haiku-5-5",
       "ok": true,
       "cost": 0.0001098
      }
     ]
    }
   }
  },
  {
   "label": "Extraction",
   "prompt": "Extract every date from this email: we meet on 3 May and again on 9 June.",
   "runs": {
    "normal": {
     "model": "claude-haiku-5-5",
     "reason": "extraction goes to claude-haiku-5-5",
     "cost": 5.38e-05,
     "baseline": 0.002152,
     "attempts": [
      {
       "model": "claude-haiku-5-5",
       "ok": true,
       "cost": 5.38e-05
      }
     ]
    },
    "outage": {
     "model": "gpt-6-luna",
     "reason": "extraction goes to claude-haiku-5-5; claude-haiku-5-5 was unavailable, so gpt-6-luna answered",
     "cost": 5.53e-05,
     "baseline": 0.002212,
     "attempts": [
      {
       "model": "claude-haiku-5-5",
       "ok": false,
       "cost": 0
      },
      {
       "model": "claude-haiku-5-5",
       "ok": false,
       "cost": 0
      },
      {
       "model": "gpt-6-luna",
       "ok": true,
       "cost": 5.53e-05
      }
     ]
    },
    "budget": {
     "model": "claude-haiku-5-5",
     "reason": "extraction goes to claude-haiku-5-5",
     "cost": 5.38e-05,
     "baseline": 0.002152,
     "attempts": [
      {
       "model": "claude-haiku-5-5",
       "ok": true,
       "cost": 5.38e-05
      }
     ]
    }
   }
  },
  {
   "label": "Easy sum, checked",
   "prompt": "What is 17 x 24? End with 'Answer:' and the number.",
   "runs": {
    "normal": {
     "model": "claude-haiku-5-5",
     "reason": "claude-haiku-5-5 and gpt-6-luna agreed",
     "cost": 0.0001144,
     "baseline": 0.003548,
     "attempts": [
      {
       "model": "claude-haiku-5-5",
       "ok": true,
       "cost": 8.87e-05
      },
      {
       "model": "gpt-6-luna",
       "ok": true,
       "cost": 2.57e-05
      }
     ]
    },
    "outage": {
     "model": "gpt-6.3-astra",
     "reason": "the cheap models could not be compared, so gpt-6.3-astra decided",
     "cost": 0.0069217,
     "baseline": 0.003448,
     "attempts": [
      {
       "model": "claude-haiku-5-5",
       "ok": false,
       "cost": 0
      },
      {
       "model": "gpt-6-luna",
       "ok": true,
       "cost": 2.57e-05
      },
      {
       "model": "claude-haiku-5-5",
       "ok": false,
       "cost": 0
      },
      {
       "model": "claude-opus-5-6",
       "ok": false,
       "cost": 0
      },
      {
       "model": "claude-opus-5-6",
       "ok": false,
       "cost": 0
      },
      {
       "model": "gpt-6.3-astra",
       "ok": true,
       "cost": 0.006896
      }
     ]
    },
    "budget": {
     "model": "claude-haiku-5-5",
     "reason": "over the daily budget, so one cheap model, unchecked",
     "cost": 8.87e-05,
     "baseline": 0.003548,
     "attempts": [
      {
       "model": "claude-haiku-5-5",
       "ok": true,
       "cost": 8.87e-05
      }
     ]
    }
   }
  },
  {
   "label": "Hard sum, checked",
   "prompt": "How many primes are there below 1,000? End with 'Answer:' and the number.",
   "runs": {
    "normal": {
     "model": "claude-opus-5-6",
     "reason": "the cheap models did not agree, so claude-opus-5-6 decided",
     "cost": 0.0017171,
     "baseline": 0.001592,
     "attempts": [
      {
       "model": "claude-haiku-5-5",
       "ok": true,
       "cost": 2.98e-05
      },
      {
       "model": "gpt-6-luna",
       "ok": true,
       "cost": 9.53e-05
      },
      {
       "model": "claude-opus-5-6",
       "ok": true,
       "cost": 0.001592
      }
     ]
    },
    "outage": {
     "model": "gpt-6.3-astra",
     "reason": "the cheap models could not be compared, so gpt-6.3-astra decided",
     "cost": 0.0023193,
     "baseline": 0.001112,
     "attempts": [
      {
       "model": "claude-haiku-5-5",
       "ok": false,
       "cost": 0
      },
      {
       "model": "gpt-6-luna",
       "ok": true,
       "cost": 9.53e-05
      },
      {
       "model": "claude-haiku-5-5",
       "ok": false,
       "cost": 0
      },
      {
       "model": "claude-opus-5-6",
       "ok": false,
       "cost": 0
      },
      {
       "model": "claude-opus-5-6",
       "ok": false,
       "cost": 0
      },
      {
       "model": "gpt-6.3-astra",
       "ok": true,
       "cost": 0.002224
      }
     ]
    },
    "budget": {
     "model": "claude-haiku-5-5",
     "reason": "over the daily budget, so one cheap model, unchecked",
     "cost": 2.98e-05,
     "baseline": 0.001192,
     "attempts": [
      {
       "model": "claude-haiku-5-5",
       "ok": true,
       "cost": 2.98e-05
      }
     ]
    }
   }
  }
 ],
 "slices": {
  "short answers": {
   "prompts": 1007,
   "policies": {
    "always gpt-5": {
     "accuracy": 0.8629592850049652,
     "usd_per_1000": 15.385695134061569,
     "saving": 0.0,
     "gap": 0.0,
     "gap_95": [
      0.0,
      0.0
     ],
     "edge_over_blind_mix": 0.0,
     "edge_95": [
      0.0,
      0.0
     ],
     "passes": false
    },
    "always qwen3-235b-a22b-2507": {
     "accuracy": 0.8093346573982125,
     "usd_per_1000": 0.7128811420059583,
     "saving": 0.9536659776633849,
     "gap": -0.05362462760675273,
     "gap_95": [
      -0.07447864945382324,
      -0.031777557100297914
     ],
     "edge_over_blind_mix": -0.01206012237344419,
     "edge_95": [
      -0.03192485490177124,
      0.007835453836049836
     ],
     "passes": false
    },
    "always deepseek-v3.1-terminus": {
     "accuracy": 0.8212512413108243,
     "usd_per_1000": 0.6583325620655412,
     "saving": 0.9572113865295502,
     "gap": -0.041708043694141016,
     "gap_95": [
      -0.06156901688182721,
      -0.021847070506454815
     ],
     "edge_over_blind_mix": 0.0,
     "edge_95": [
      0.0,
      0.0
     ],
     "passes": false
    },
    "always gemini-2.5-flash": {
     "accuracy": 0.8033763654419066,
     "usd_per_1000": 4.909728798411122,
     "saving": 0.6808900244265379,
     "gap": -0.05958291956305859,
     "gap_95": [
      -0.08242303872889771,
      -0.036742800397219465
     ],
     "edge_over_blind_mix": -0.030054715695929025,
     "edge_95": [
      -0.05078765704555194,
      -0.009947622307618703
     ],
     "passes": false
    },
    "always gpt-5-chat": {
     "accuracy": 0.8033763654419066,
     "usd_per_1000": 4.975597132571996,
     "saving": 0.6766088831724745,
     "gap": -0.05958291956305859,
     "gap_95": [
      -0.0804369414101291,
      -0.039721946375372394
     ],
     "edge_over_blind_mix": -0.030243622033579498,
     "edge_95": [
      -0.04888546543585628,
      -0.01101279071869977
     ],
     "passes": false
    },
    "always claude-sonnet-4": {
     "accuracy": 0.82025819265144,
     "usd_per_1000": 8.92756802383317,
     "saving": 0.4197488026349292,
     "gap": -0.04270109235352532,
     "gap_95": [
      -0.06256206554121152,
      -0.021847070506454815
     ],
     "edge_over_blind_mix": -0.024695804664739446,
     "edge_95": [
      -0.04254894523034564,
      -0.006953734835753573
     ],
     "passes": false
    },
    "LiteLLM complexity router": {
     "accuracy": 0.8063555114200596,
     "usd_per_1000": 0.7055402383316782,
     "saving": 0.9541431029157909,
     "gap": -0.05660377358490566,
     "gap_95": [
      -0.07745779543197617,
      -0.03475670307845084
     ],
     "edge_over_blind_mix": -0.015018215090636151,
     "edge_95": [
      -0.034852941449778456,
      0.0038497823455228017
     ],
     "passes": false
    },
    "fixed": {
     "accuracy": 0.8450844091360477,
     "usd_per_1000": 10.44165028798411,
     "saving": 0.3213403621349614,
     "gap": -0.01787487586891758,
     "gap_95": [
      -0.030784508440913606,
      -0.004965243296921549
     ],
     "edge_over_blind_mix": -0.004211883139705523,
     "edge_95": [
      -0.01725892639730444,
      0.008338626882181954
     ],
     "passes": false
    },
    "learned": {
     "accuracy": 0.8351539225422046,
     "usd_per_1000": 6.666725998013903,
     "saving": 0.5666932212081341,
     "gap": -0.027805362462760674,
     "gap_95": [
      -0.044687189672293945,
      -0.010923535253227408
     ],
     "edge_over_blind_mix": -0.003316118673602065,
     "edge_95": [
      -0.018349061448792704,
      0.011754311019248112
     ],
     "passes": false
    },
    "cascade (agreement)": {
     "accuracy": 0.8550148957298908,
     "usd_per_1000": 7.107036693147965,
     "saving": 0.5380750345550475,
     "gap": -0.007944389275074478,
     "gap_95": [
      -0.020854021847070508,
      0.004965243296921549
     ],
     "edge_over_blind_mix": 0.015282070478238326,
     "edge_95": [
      0.005224523859360672,
      0.025325826686253147
     ],
     "passes": true
    },
    "cascade (agreement + code tests)": {
     "accuracy": 0.8550148957298908,
     "usd_per_1000": 7.107036693147965,
     "saving": 0.5380750345550475,
     "gap": -0.007944389275074478,
     "gap_95": [
      -0.020854021847070508,
      0.004965243296921549
     ],
     "edge_over_blind_mix": 0.015282070478238326,
     "edge_95": [
      0.005224523859360672,
      0.025325826686253147
     ],
     "passes": true
    },
    "cascade, learned elsewhere": {
     "accuracy": 0.8550148957298908,
     "usd_per_1000": 7.107036693147965,
     "saving": 0.5380750345550475,
     "gap": -0.007944389275074478,
     "gap_95": [
      -0.020854021847070508,
      0.004965243296921549
     ],
     "edge_over_blind_mix": 0.015282070478238326,
     "edge_95": [
      0.005224523859360672,
      0.025325826686253147
     ],
     "passes": true
    }
   }
  },
  "code": {
   "prompts": 317,
   "policies": {
    "always gpt-5": {
     "accuracy": 0.8675078864353313,
     "usd_per_1000": 50.6203690851735,
     "saving": 0.0,
     "gap": 0.0,
     "gap_95": [
      0.0,
      0.0
     ],
     "edge_over_blind_mix": 0.007022029322062888,
     "edge_95": [
      0.004890341849293797,
      0.009031458248599645
     ],
     "passes": false
    },
    "always qwen3-235b-a22b-2507": {
     "accuracy": 0.668769716088328,
     "usd_per_1000": 1.025549716088328,
     "saving": 0.9797403745839398,
     "gap": -0.19873817034700317,
     "gap_95": [
      -0.24921135646687698,
      -0.14826498422712933
     ],
     "edge_over_blind_mix": -0.007266002683128973,
     "edge_95": [
      -0.022836008432691058,
      0.008304003066433113
     ],
     "passes": false
    },
    "always deepseek-v3.1-terminus": {
     "accuracy": 0.6908517350157729,
     "usd_per_1000": 1.1139715772870662,
     "saving": 0.9779936101332508,
     "gap": -0.17665615141955837,
     "gap_95": [
      -0.2302839116719243,
      -0.12302839116719243
     ],
     "edge_over_blind_mix": 0.0022312264078382044,
     "edge_95": [
      -0.002549973037529369,
      0.007012425853205777
     ],
     "passes": false
    },
    "always gemini-2.5-flash": {
     "accuracy": 0.6088328075709779,
     "usd_per_1000": 5.3302318611987385,
     "saving": 0.8947018372736452,
     "gap": -0.2586750788643533,
     "gap_95": [
      -0.31230283911671924,
      -0.20504731861198738
     ],
     "edge_over_blind_mix": -0.0964168243012423,
     "edge_95": [
      -0.14586158921708417,
      -0.050382006055890625
     ],
     "passes": false
    },
    "always gpt-5-chat": {
     "accuracy": 0.6403785488958991,
     "usd_per_1000": 3.6561001577287064,
     "saving": 0.9277741307737805,
     "gap": -0.22712933753943218,
     "gap_95": [
      -0.28391167192429023,
      -0.17350157728706625
     ],
     "edge_over_blind_mix": -0.05913283835767867,
     "edge_95": [
      -0.10629835972771721,
      -0.013820636866466923
     ],
     "passes": false
    },
    "always claude-sonnet-4": {
     "accuracy": 0.6056782334384858,
     "usd_per_1000": 13.658574132492113,
     "saving": 0.7301763227069663,
     "gap": -0.2618296529968454,
     "gap_95": [
      -0.31545741324921134,
      -0.2082018927444795
     ],
     "edge_over_blind_mix": -0.12811757859471334,
     "edge_95": [
      -0.17340313566102789,
      -0.08530034169805494
     ],
     "passes": false
    },
    "LiteLLM complexity router": {
     "accuracy": 0.6845425867507886,
     "usd_per_1000": 1.0832423028391165,
     "saving": 0.9786006636771759,
     "gap": -0.1829652996845426,
     "gap_95": [
      -0.2334384858044164,
      -0.13249211356466878
     ],
     "edge_over_blind_mix": 0.0002956737165287881,
     "edge_95": [
      -0.024975867049610502,
      0.025236593059936908
     ],
     "passes": false
    },
    "fixed": {
     "accuracy": 0.8643533123028391,
     "usd_per_1000": 50.090702145110406,
     "saving": 0.010463513989237838,
     "gap": -0.0031545741324921135,
     "gap_95": [
      -0.00946372239747634,
      0.0
     ],
     "edge_over_blind_mix": 0.005682938680021449,
     "edge_95": [
      -0.0017348019936617057,
      0.010731265558052181
     ],
     "passes": false
    },
    "learned": {
     "accuracy": 0.8580441640378549,
     "usd_per_1000": 47.40121239747634,
     "saving": 0.06359409751202372,
     "gap": -0.00946372239747634,
     "gap_95": [
      -0.025236593059936908,
      0.006309148264984227
     ],
     "edge_over_blind_mix": 0.008592270681115986,
     "edge_95": [
      -0.008470313772672601,
      0.024297173756394317
     ],
     "passes": false
    },
    "cascade (agreement)": {
     "accuracy": 0.8675078864353313,
     "usd_per_1000": 50.6203690851735,
     "saving": 0.0,
     "gap": 0.0,
     "gap_95": [
      0.0,
      0.0
     ],
     "edge_over_blind_mix": 0.007022029322062888,
     "edge_95": [
      0.004890341849293797,
      0.009031458248599645
     ],
     "passes": false
    },
    "cascade (agreement + code tests)": {
     "accuracy": 0.9085173501577287,
     "usd_per_1000": 31.41640804416404,
     "saving": 0.3793722050642697,
     "gap": 0.04100946372239748,
     "gap_95": [
      0.022082018927444796,
      0.06309148264984227
     ],
     "edge_over_blind_mix": 0.11385488428171095,
     "edge_95": [
      0.09177207111785034,
      0.13616686401360642
     ],
     "passes": false
    },
    "cascade, learned elsewhere": {
     "accuracy": 0.8580441640378549,
     "usd_per_1000": 47.40121239747634,
     "saving": 0.06359409751202372,
     "gap": -0.00946372239747634,
     "gap_95": [
      -0.025236593059936908,
      0.006309148264984227
     ],
     "edge_over_blind_mix": 0.008592270681115986,
     "edge_95": [
      -0.008470313772672601,
      0.024297173756394317
     ],
     "passes": false
    }
   }
  },
  "facts": {
   "prompts": 1291,
   "policies": {
    "always gpt-5": {
     "accuracy": 0.4810224632068164,
     "usd_per_1000": 13.16475213013168,
     "saving": 0.0,
     "gap": 0.0,
     "gap_95": [
      0.0,
      0.0
     ],
     "edge_over_blind_mix": -0.044926413632842756,
     "edge_95": [
      -0.07745933384972889,
      -0.012393493415956624
     ],
     "passes": false
    },
    "always qwen3-235b-a22b-2507": {
     "accuracy": 0.5259488768396592,
     "usd_per_1000": 0.048071138652207586,
     "saving": 0.9963484964869045,
     "gap": 0.044926413632842756,
     "gap_95": [
      0.011618900077459334,
      0.07823392718822618
     ],
     "edge_over_blind_mix": 0.0,
     "edge_95": [
      0.0,
      0.0
     ],
     "passes": false
    },
    "always deepseek-v3.1-terminus": {
     "accuracy": 0.24786986831913246,
     "usd_per_1000": 0.18807509682416731,
     "saving": 0.985713738096618,
     "gap": -0.23315259488768397,
     "gap_95": [
      -0.26258714175058095,
      -0.203718048024787
     ],
     "edge_over_blind_mix": -0.27807900852052675,
     "edge_95": [
      -0.308288148721921,
      -0.24786986831913246
     ],
     "passes": false
    },
    "always gemini-2.5-flash": {
     "accuracy": 0.3005422153369481,
     "usd_per_1000": 0.1119543764523625,
     "saving": 0.9914958994027605,
     "gap": -0.18048024786986833,
     "gap_95": [
      -0.2099147947327653,
      -0.15182029434546862
     ],
     "edge_over_blind_mix": -0.22540666150271108,
     "edge_95": [
      -0.2571649883810999,
      -0.19442292796281951
     ],
     "passes": false
    },
    "always gpt-5-chat": {
     "accuracy": 0.4120836560805577,
     "usd_per_1000": 0.5623589756003099,
     "saving": 0.9572829803370795,
     "gap": -0.06893880712625872,
     "gap_95": [
      -0.09527498063516654,
      -0.041828040278853604
     ],
     "edge_over_blind_mix": -0.11386522075910147,
     "edge_95": [
      -0.1463981409759876,
      -0.08133230054221534
     ],
     "passes": false
    },
    "always claude-sonnet-4": {
     "accuracy": 0.1409759876065066,
     "usd_per_1000": 1.7039907048799379,
     "saving": 0.8705641634543335,
     "gap": -0.3400464756003098,
     "gap_95": [
      -0.36715724244771497,
      -0.31216111541440744
     ],
     "edge_over_blind_mix": -0.3849728892331526,
     "edge_95": [
      -0.4144074360960496,
      -0.3570875290472502
     ],
     "passes": false
    },
    "LiteLLM complexity router": {
     "accuracy": 0.5251742835011619,
     "usd_per_1000": 0.049933942680092956,
     "saving": 0.9962069971248602,
     "gap": 0.044151820294345466,
     "gap_95": [
      0.010844306738962044,
      0.0766847405112316
     ],
     "edge_over_blind_mix": -0.000774593338497289,
     "edge_95": [
      -0.0038729666924864447,
      0.0023237800154918666
     ],
     "passes": false
    },
    "fixed": {
     "accuracy": 0.5274980635166537,
     "usd_per_1000": 0.3927609992254067,
     "saving": 0.9701657125525023,
     "gap": 0.046475600309837335,
     "gap_95": [
      0.013168086754453912,
      0.07900852052672347
     ],
     "edge_over_blind_mix": 0.001549186676994578,
     "edge_95": [
      -0.003098373353989156,
      0.006196746707978312
     ],
     "passes": false
    },
    "learned": {
     "accuracy": 0.5453137103020914,
     "usd_per_1000": 4.415863762587142,
     "saving": 0.6645691678098482,
     "gap": 0.06429124709527498,
     "gap_95": [
      0.037955073586367155,
      0.0906274206041828
     ],
     "edge_over_blind_mix": 0.019364833462432222,
     "edge_95": [
      -0.0023237800154918666,
      0.041053446940356314
     ],
     "passes": false
    },
    "cascade (agreement)": {
     "accuracy": 0.4810224632068164,
     "usd_per_1000": 13.16475213013168,
     "saving": 0.0,
     "gap": 0.0,
     "gap_95": [
      0.0,
      0.0
     ],
     "edge_over_blind_mix": -0.044926413632842756,
     "edge_95": [
      -0.07745933384972889,
      -0.012393493415956624
     ],
     "passes": false
    },
    "cascade (agreement + code tests)": {
     "accuracy": 0.4810224632068164,
     "usd_per_1000": 13.16475213013168,
     "saving": 0.0,
     "gap": 0.0,
     "gap_95": [
      0.0,
      0.0
     ],
     "edge_over_blind_mix": -0.044926413632842756,
     "edge_95": [
      -0.07745933384972889,
      -0.012393493415956624
     ],
     "passes": false
    },
    "cascade, learned elsewhere": {
     "accuracy": 0.5453137103020914,
     "usd_per_1000": 4.415863762587142,
     "saving": 0.6645691678098482,
     "gap": 0.06429124709527498,
     "gap_95": [
      0.037955073586367155,
      0.0906274206041828
     ],
     "edge_over_blind_mix": 0.019364833462432222,
     "edge_95": [
      -0.0023237800154918666,
      0.041053446940356314
     ],
     "passes": false
    }
   }
  },
  "reasoning and code": {
   "prompts": 1324,
   "policies": {
    "always gpt-5": {
     "accuracy": 0.8640483383685801,
     "usd_per_1000": 23.8217915407855,
     "saving": 0.0,
     "gap": 0.0,
     "gap_95": [
      0.0,
      0.0
     ],
     "edge_over_blind_mix": 0.0011309167652167281,
     "edge_95": [
      0.000830877623424535,
      0.0014309559070089216
     ],
     "passes": false
    },
    "always qwen3-235b-a22b-2507": {
     "accuracy": 0.775679758308157,
     "usd_per_1000": 0.7877421223564955,
     "saving": 0.9669318690406725,
     "gap": -0.08836858006042296,
     "gap_95": [
      -0.10876132930513595,
      -0.06797583081570997
     ],
     "edge_over_blind_mix": -0.014391858656800966,
     "edge_95": [
      -0.034049291017910085,
      0.0044848345681256785
     ],
     "passes": false
    },
    "always deepseek-v3.1-terminus": {
     "accuracy": 0.7900302114803626,
     "usd_per_1000": 0.7674243806646527,
     "saving": 0.9677847747365794,
     "gap": -0.07401812688821752,
     "gap_95": [
      -0.09365558912386707,
      -0.054380664652567974
     ],
     "edge_over_blind_mix": 0.014350453172205438,
     "edge_95": [
      -0.004531722054380665,
      0.034006797583081644
     ],
     "passes": false
    },
    "always gemini-2.5-flash": {
     "accuracy": 0.756797583081571,
     "usd_per_1000": 5.010408157099698,
     "saving": 0.789671228189478,
     "gap": -0.10725075528700906,
     "gap_95": [
      -0.1299093655589124,
      -0.08610271903323263
     ],
     "edge_over_blind_mix": -0.046628329492999956,
     "edge_95": [
      -0.06572617770729045,
      -0.027385891578176176
     ],
     "passes": false
    },
    "always gpt-5-chat": {
     "accuracy": 0.7643504531722054,
     "usd_per_1000": 4.65967527379154,
     "saving": 0.8043944232400124,
     "gap": -0.09969788519637462,
     "gap_95": [
      -0.12084592145015106,
      -0.08006042296072508
     ],
     "edge_over_blind_mix": -0.03796625716729133,
     "edge_95": [
      -0.05646636293104523,
      -0.019830129868765565
     ],
     "passes": false
    },
    "always claude-sonnet-4": {
     "accuracy": 0.7688821752265861,
     "usd_per_1000": 10.060293806646525,
     "saving": 0.5776852555601368,
     "gap": -0.09516616314199396,
     "gap_95": [
      -0.1163141993957704,
      -0.07477341389728097
     ],
     "edge_over_blind_mix": -0.05051413737581737,
     "edge_95": [
      -0.06771776379747853,
      -0.03289148110750682
     ],
     "passes": false
    },
    "LiteLLM complexity router": {
     "accuracy": 0.777190332326284,
     "usd_per_1000": 0.7959719259818732,
     "saving": 0.9665863952919291,
     "gap": -0.08685800604229607,
     "gap_95": [
      -0.10800604229607251,
      -0.06722054380664652
     ],
     "edge_over_blind_mix": -0.012907311615356137,
     "edge_95": [
      -0.029520890671552124,
      0.003699386577444182
     ],
     "passes": false
    },
    "fixed": {
     "accuracy": 0.8496978851963746,
     "usd_per_1000": 19.934663459214498,
     "saving": 0.1631753042131956,
     "gap": -0.014350453172205438,
     "gap_95": [
      -0.02416918429003021,
      -0.004531722054380665
     ],
     "edge_over_blind_mix": -0.0009263886546864231,
     "edge_95": [
      -0.010954150643159806,
      0.009021834962650192
     ],
     "passes": false
    },
    "learned": {
     "accuracy": 0.8406344410876133,
     "usd_per_1000": 16.419620400302115,
     "saving": 0.31073108535141303,
     "gap": -0.023413897280966767,
     "gap_95": [
      -0.03700906344410876,
      -0.010574018126888218
     ],
     "edge_over_blind_mix": 0.0011265860352481275,
     "edge_95": [
      -0.011733734124390044,
      0.01345764474455029
     ],
     "passes": false
    },
    "cascade (agreement)": {
     "accuracy": 0.8580060422960725,
     "usd_per_1000": 17.525259025679762,
     "saving": 0.26431817709114747,
     "gap": -0.006042296072507553,
     "gap_95": [
      -0.01661631419939577,
      0.004531722054380665
     ],
     "edge_over_blind_mix": 0.015001575169909501,
     "edge_95": [
      0.006478684690186953,
      0.02384321755858964
     ],
     "passes": false
    },
    "cascade (agreement + code tests)": {
     "accuracy": 0.8678247734138973,
     "usd_per_1000": 12.92733179758308,
     "saving": 0.4573316714886838,
     "gap": 0.0037764350453172208,
     "gap_95": [
      -0.0075528700906344415,
      0.015105740181268883
     ],
     "edge_over_blind_mix": 0.039361375576730306,
     "edge_95": [
      0.029686509936820708,
      0.04920917042746724
     ],
     "passes": false
    },
    "cascade, learned elsewhere": {
     "accuracy": 0.8557401812688822,
     "usd_per_1000": 16.75450927492447,
     "saving": 0.29667299597350083,
     "gap": -0.008308157099697885,
     "gap_95": [
      -0.0188821752265861,
      0.0022658610271903325
     ],
     "edge_over_blind_mix": 0.015173231087685795,
     "edge_95": [
      0.00579672317080925,
      0.02434842545614384
     ],
     "passes": false
    }
   }
  },
  "everything": {
   "prompts": 2615,
   "policies": {
    "always gpt-5": {
     "accuracy": 0.6749521988527725,
     "usd_per_1000": 18.560515105162523,
     "saving": 0.0,
     "gap": 0.0,
     "gap_95": [
      0.0,
      0.0
     ],
     "edge_over_blind_mix": 0.0002873523261681367,
     "edge_95": [
      3.896302727703086e-05,
      0.0005357416250592424
     ],
     "passes": false
    },
    "always qwen3-235b-a22b-2507": {
     "accuracy": 0.6523900573613767,
     "usd_per_1000": 0.42257377055449336,
     "saving": 0.9772326485466475,
     "gap": -0.022562141491395793,
     "gap_95": [
      -0.04282982791586998,
      -0.0030592734225621415
     ],
     "edge_over_blind_mix": -1.3745643790405856e-05,
     "edge_95": [
      -2.5627471473638038e-05,
      -1.8638161071736756e-06
     ],
     "passes": false
    },
    "always deepseek-v3.1-terminus": {
     "accuracy": 0.5223709369024857,
     "usd_per_1000": 0.4814052887189292,
     "saving": 0.974062934892091,
     "gap": -0.15258126195028682,
     "gap_95": [
      -0.17093690248565965,
      -0.13422562141491395
     ],
     "edge_over_blind_mix": -0.13010507115407782,
     "edge_95": [
      -0.14923279582801272,
      -0.11176101211068357
     ],
     "passes": false
    },
    "always gemini-2.5-flash": {
     "accuracy": 0.5315487571701721,
     "usd_per_1000": 2.5920892925430215,
     "saving": 0.860343892512873,
     "gap": -0.14340344168260039,
     "gap_95": [
      -0.1621414913957935,
      -0.1254302103250478
     ],
     "edge_over_blind_mix": -0.12351773387463871,
     "edge_95": [
      -0.14196469047314572,
      -0.10578387489755152
     ],
     "passes": false
    },
    "always gpt-5-chat": {
     "accuracy": 0.5904397705544933,
     "usd_per_1000": 2.63687017208413,
     "saving": 0.8579311965673465,
     "gap": -0.08451242829827915,
     "gap_95": [
      -0.10133843212237094,
      -0.06768642447418738
     ],
     "edge_over_blind_mix": -0.06468168092325761,
     "edge_95": [
      -0.08252868102045935,
      -0.046355961809643235
     ],
     "passes": false
    },
    "always claude-sonnet-4": {
     "accuracy": 0.4588910133843212,
     "usd_per_1000": 5.93486845124283,
     "saving": 0.6802422552598191,
     "gap": -0.21606118546845124,
     "gap_95": [
      -0.2344168260038241,
      -0.19847036328871892
     ],
     "edge_over_blind_mix": -0.20027813467991573,
     "edge_95": [
      -0.21668297016479807,
      -0.18425553128377842
     ],
     "passes": false
    },
    "LiteLLM complexity router": {
     "accuracy": 0.652772466539197,
     "usd_per_1000": 0.4276602485659656,
     "saving": 0.9769586002251083,
     "gap": -0.022179732313575527,
     "gap_95": [
      -0.04206500956022945,
      -0.0030497131931166
     ],
     "edge_over_blind_mix": 0.00036242080194162033,
     "edge_95": [
      -0.004990647054780036,
      0.005715149872631435
     ],
     "passes": false
    },
    "fixed": {
     "accuracy": 0.6906309751434034,
     "usd_per_1000": 10.287016776290631,
     "saving": 0.4457580127488302,
     "gap": 0.015678776290630976,
     "gap_95": [
      -0.0015296367112810707,
      0.03288718929254302
     ],
     "edge_over_blind_mix": 0.026120351909060948,
     "edge_95": [
      0.016302738210142918,
      0.0362908060050755
     ],
     "passes": false
    },
    "learned": {
     "accuracy": 0.6948374760994264,
     "usd_per_1000": 10.49348280210325,
     "saving": 0.4346340743967534,
     "gap": 0.01988527724665392,
     "gap_95": [
      0.004588910133843212,
      0.03518164435946463
     ],
     "edge_over_blind_mix": 0.030073453148902037,
     "edge_95": [
      0.01925544248270841,
      0.04102831341435529
     ],
     "passes": false
    },
    "cascade (agreement)": {
     "accuracy": 0.6718929254302103,
     "usd_per_1000": 15.37251929254302,
     "saving": 0.1717622487606918,
     "gap": -0.0030592734225621415,
     "gap_95": [
      -0.00803059273422562,
      0.0019120458891013384
     ],
     "edge_over_blind_mix": 0.0011407673516313614,
     "edge_95": [
      -0.004347513647439677,
      0.006423764711693753
     ],
     "passes": false
    },
    "cascade (agreement + code tests)": {
     "accuracy": 0.6768642447418738,
     "usd_per_1000": 13.044543900573617,
     "saving": 0.29718847636155665,
     "gap": 0.0019120458891013384,
     "gap_95": [
      -0.0038240917782026767,
      0.0076481835564053535
     ],
     "edge_over_blind_mix": 0.008969255542686072,
     "edge_95": [
      0.00174470694794653,
      0.01592746132660249
     ],
     "passes": false
    },
    "cascade, learned elsewhere": {
     "accuracy": 0.7024856596558318,
     "usd_per_1000": 10.66304030497132,
     "saving": 0.4254986866175151,
     "gap": 0.027533460803059275,
     "gap_95": [
      0.01338432122370937,
      0.04206500956022945
     ],
     "edge_over_blind_mix": 0.03751353552772058,
     "edge_95": [
      0.027246187595198472,
      0.04794931202601046
     ],
     "passes": false
    }
   }
  }
 }
};
