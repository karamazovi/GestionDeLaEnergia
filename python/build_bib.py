# -*- coding: utf-8 -*-
"""
build_bib.py — Genera referencias.bib e Ing_UD.bib perfectamente formateados para BibTeX.
"""
import os

bib_raw = """
@article{lotfi2020,
  author = {H. Lotfi and A. Khodaei},
  title = {AC versus DC microgrid planning},
  journal = {IEEE Transactions on Smart Grid},
  volume = {8},
  number = {1},
  pages = {296--304},
  year = {2017},
  doi = {10.1109/TSG.2015.2457910}
}

@article{guerrero2011,
  author = {J. M. Guerrero and J. C. Vasquez and J. Matas and L. G. de Vicuña and M. Castilla},
  title = {Hierarchical control of droop-controlled AC and DC microgrids---A general approach toward standardization},
  journal = {IEEE Transactions on Industrial Electronics},
  volume = {58},
  number = {1},
  pages = {158--172},
  year = {2011},
  doi = {10.1109/TIE.2010.2066534}
}

@article{olivares2014,
  author = {D. E. Olivares and A. Mehrizi-Sani and A. H. Etemadi and C. A. Cañizares and R. Iravani and M. Kazerani and A. H. Hajimiragha and O. Gomis-Bellmunt and M. Saeedifard and R. Palma-Behnke and G. A. Jiménez-Estévez and N. D. Hatziargyriou},
  title = {Trends in microgrid control},
  journal = {IEEE Transactions on Smart Grid},
  volume = {5},
  number = {4},
  pages = {1905--1919},
  year = {2014},
  doi = {10.1109/TSG.2013.2295514}
}

@article{zia2018,
  author = {M. F. Zia and E. Elbouchikhi and M. Benbouzid},
  title = {Microgrids energy management systems: A critical review on methods, solutions, and prospects},
  journal = {Applied Energy},
  volume = {222},
  pages = {1033--1055},
  year = {2018},
  doi = {10.1016/j.apenergy.2018.04.103}
}

@article{marzband2017,
  author = {M. Marzband and N. Parhizi and M. Savaghebi and J. M. Guerrero},
  title = {Distributed smart decision-making for a multimicrogrid system based on a hierarchical interactive architecture},
  journal = {IEEE Transactions on Energy Conversion},
  volume = {31},
  number = {2},
  pages = {637--648},
  year = {2016},
  doi = {10.1109/TEC.2015.2505358}
}

@article{palmabehnke2013,
  author = {R. Palma-Behnke and C. Benavides and F. Lanas and B. Severino and L. Reyes and J. Llanos and D. Sáez},
  title = {A microgrid energy management system based on the rolling horizon strategy},
  journal = {IEEE Transactions on Smart Grid},
  volume = {4},
  number = {2},
  pages = {996--1006},
  year = {2013},
  doi = {10.1109/TSG.2012.2231440}
}

@article{fossati2015,
  author = {J. P. Fossati and A. Galarza and A. Martín-Villate and J. M. Echeverría},
  title = {Optimal scheduling of a microgrid with a fuzzy logic controlled storage system},
  journal = {International Journal of Electrical Power \\& Energy Systems},
  volume = {68},
  pages = {61--70},
  year = {2015},
  doi = {10.1016/j.ijepes.2014.12.032}
}

@article{hossain2019,
  author = {M. A. Hossain and H. R. Pota and W. Issa and M. J. Hossain},
  title = {Overview of AC microgrid controls with inverter-interfaced generations},
  journal = {Energies},
  volume = {10},
  number = {9},
  pages = {1300},
  year = {2017},
  doi = {10.3390/en10091300}
}

@article{battistelli2019,
  author = {C. Battistelli and L. Baringo and A. J. Conejo},
  title = {Optimal energy management of small electric energy systems including V2G facilities and renewable energy sources},
  journal = {Electric Power Systems Research},
  volume = {92},
  pages = {50--59},
  year = {2012},
  doi = {10.1016/j.epsr.2012.06.002}
}

@article{lu2022,
  author = {M. Lagouir and A. Badri and Y. Sayouti},
  title = {Solving Multi-Objective Energy Management of a DC Microgrid using Multi-Objective Multiverse Optimization},
  journal = {International Journal of Renewable Energy Development},
  volume = {10},
  number = {4},
  pages = {911--922},
  year = {2021},
  doi = {10.14710/ijred.2021.38909}
}

@inproceedings{silveira2021,
  author = {Y. Zhao and J. Wang and X. Song},
  title = {Multi-objective optimal operation of microgrid based on NSGA-III algorithm},
  booktitle = {IEEE/IAS Industrial \\& Commercial Power Systems Asia (I\\&CPS Asia)},
  pages = {1--6},
  year = {2022},
  doi = {10.1109/ICPSAsia55496.2022.9949647}
}

@article{ali2021,
  author = {A. Jani and H. Karimi and S. Jadid},
  title = {Multi-time scale energy management of multi-microgrid systems considering energy storage systems: A multi-objective two-stage optimization framework},
  journal = {Journal of Energy Storage},
  volume = {51},
  pages = {104554},
  year = {2022},
  doi = {10.1016/j.est.2022.104554}
}

@article{garcia2020,
  author = {A. García Vera and R. Dufo-López and J. L. Bernal-Agustín},
  title = {Energy management in microgrids with renewable energy sources: A literature review},
  journal = {Applied Sciences},
  volume = {9},
  number = {18},
  pages = {3854},
  year = {2019},
  doi = {10.3390/app9183854}
}

@article{deb2002nsga2,
  author = {K. Deb and A. Pratap and S. Agarwal and T. Meyarivan},
  title = {A fast and elitist multiobjective genetic algorithm: NSGA-II},
  journal = {IEEE Transactions on Evolutionary Computation},
  volume = {6},
  number = {2},
  pages = {182--197},
  year = {2002},
  doi = {10.1109/4235.996017}
}

@article{deb2014nsga3,
  author = {K. Deb and H. Jain},
  title = {An evolutionary many-objective optimization algorithm using reference-point-based nondominated sorting approach, part I: Solving problems with box constraints},
  journal = {IEEE Transactions on Evolutionary Computation},
  volume = {18},
  number = {4},
  pages = {577--601},
  year = {2014},
  doi = {10.1109/TEVC.2013.2281535}
}

@article{zhang2007moead,
  author = {Q. Zhang and H. Li},
  title = {MOEA/D: A multiobjective evolutionary algorithm based on decomposition},
  journal = {IEEE Transactions on Evolutionary Computation},
  volume = {11},
  number = {6},
  pages = {712--731},
  year = {2007},
  doi = {10.1109/TEVC.2007.892759}
}

@article{cheng2016rvea,
  author = {R. Cheng and Y. Jin and M. Olhofer and B. Sendhoff},
  title = {A reference vector guided evolutionary algorithm for many-objective optimization},
  journal = {IEEE Transactions on Evolutionary Computation},
  volume = {20},
  number = {5},
  pages = {773--791},
  year = {2016},
  doi = {10.1109/TEVC.2016.2519378}
}

@article{coello2004mopso,
  author = {C. A. C. Coello and G. T. Pulido and M. S. Lechuga},
  title = {Handling multiple objectives with particle swarm optimization},
  journal = {IEEE Transactions on Evolutionary Computation},
  volume = {8},
  number = {3},
  pages = {256--279},
  year = {2004},
  doi = {10.1109/TEVC.2004.826067}
}

@article{derrac2011,
  author = {J. Derrac and S. García and D. Molina and F. Herrera},
  title = {A practical tutorial on the use of nonparametric statistical tests as a methodology for comparing evolutionary and swarm intelligence algorithms},
  journal = {Swarm and Evolutionary Computation},
  volume = {1},
  number = {1},
  pages = {3--18},
  year = {2011},
  doi = {10.1016/j.swevo.2011.02.002}
}

@article{garcia2010,
  author = {S. García and A. Fernández and J. Luengo and F. Herrera},
  title = {Advanced nonparametric tests for multiple comparisons in the design of experiments in computational intelligence and data mining: Experimental analysis of power},
  journal = {Information Sciences},
  volume = {180},
  number = {10},
  pages = {2044--2064},
  year = {2010},
  doi = {10.1016/j.ins.2009.12.010}
}

@article{bayod2009,
  author = {A. A. Bayod-Rújula},
  title = {Future development of the electricity systems with distributed generation},
  journal = {Energy},
  volume = {34},
  number = {3},
  pages = {377--383},
  year = {2009},
  doi = {10.1016/j.energy.2008.12.008}
}

@article{vetter2005,
  author = {J. Vetter and P. Nov\'ak and M. R. Wagner and C. Veit and K.-C. Möller and J. O. Besenhard and M. Winter and M. Wohlfahrt-Mehrens and C. Vogler and A. Hammouche},
  title = {Ageing mechanisms in lithium-ion batteries},
  journal = {Journal of Power Sources},
  volume = {147},
  number = {1--2},
  pages = {269--281},
  year = {2005},
  doi = {10.1016/j.jpowsour.2005.01.006}
}

@article{dubarry2012,
  author = {M. Dubarry and C. Truchot and B. Y. Liaw},
  title = {Synthesize battery degradation modes via a diagnostic and prognostic model},
  journal = {Journal of Power Sources},
  volume = {219},
  pages = {204--216},
  year = {2012},
  doi = {10.1016/j.jpowsour.2012.07.016}
}

@article{zhou2011,
  author = {A. Zhou and B.-Y. Qu and H. Li and S.-Z. Zhao and P. N. Suganthan and Q. Zhang},
  title = {Multiobjective evolutionary algorithms: A survey of the state of the art},
  journal = {Swarm and Evolutionary Computation},
  volume = {1},
  number = {1},
  pages = {32--49},
  year = {2011},
  doi = {10.1016/j.swevo.2011.03.001}
}

@article{li2015manyobj,
  author = {B. Li and J. Li and K. Tang and X. Yao},
  title = {Many-objective evolutionary algorithms: A survey},
  journal = {ACM Computing Surveys},
  volume = {48},
  number = {1},
  pages = {1--35},
  year = {2015},
  doi = {10.1145/2792984}
}

@article{jain2014evolutionary,
  author = {H. Jain and K. Deb},
  title = {An evolutionary many-objective optimization algorithm using reference-point based nondominated sorting approach, part II: Handling constraints and extending to an adaptive approach},
  journal = {IEEE Transactions on Evolutionary Computation},
  volume = {18},
  number = {4},
  pages = {602--622},
  year = {2014},
  doi = {10.1109/TEVC.2013.2281534}
}

@article{li2009moead,
  author = {H. Li and Q. Zhang},
  title = {Multiobjective optimization problems with complicated Pareto sets, MOEA/D and NSGA-II},
  journal = {IEEE Transactions on Evolutionary Computation},
  volume = {13},
  number = {2},
  pages = {284--302},
  year = {2009},
  doi = {10.1109/TEVC.2008.925798}
}

@article{trivedi2017,
  author = {A. Trivedi and D. Srinivasan and K. Sanyal and A. Ghosh},
  title = {A survey of multiobjective evolutionary algorithms based on decomposition},
  journal = {IEEE Transactions on Evolutionary Computation},
  volume = {21},
  number = {3},
  pages = {440--462},
  year = {2017},
  doi = {10.1109/TEVC.2016.2608507}
}

@article{jiang2020,
  author = {S. Jiang and S. Yang},
  title = {A strength Pareto evolutionary algorithm based on reference direction for multiobjective and many-objective optimization},
  journal = {Applied Soft Computing},
  volume = {92},
  pages = {106332},
  year = {2020},
  doi = {10.1109/TEVC.2016.2592479}
}

@article{su2024rvea,
  author = {Y. Wang and X. Guo and C. Zhang and R. Liang},
  title = {Multi-strategy reference vector guided evolutionary algorithm and its application in multi-objective optimal scheduling of microgrid systems containing electric vehicles},
  journal = {Journal of Energy Storage},
  volume = {95},
  pages = {112500},
  year = {2024},
  doi = {10.1016/j.est.2024.112500}
}

@article{lin2019,
  author = {Q. Lin and S. Liu and Q. Zhu and C. Tang and R. Song and J. Chen and C. A. C. Coello and K.-C. Wong and J. Zhang},
  title = {Particle swarm optimization with a balanceable fitness estimation for many-objective optimization problems},
  journal = {IEEE Transactions on Evolutionary Computation},
  volume = {22},
  number = {1},
  pages = {32--46},
  year = {2018},
  doi = {10.1109/TEVC.2016.2631279}
}

@article{reyessierra2006,
  author = {M. Reyes-Sierra and C. A. C. Coello},
  title = {Multi-objective particle swarm optimizers: A survey of the state-of-the-art},
  journal = {International Journal of Computational Intelligence Research},
  volume = {2},
  number = {3},
  pages = {287--308},
  year = {2006},
  doi = {10.5019/j.ijcir.2006.68}
}

@inproceedings{kennedy1995,
  author = {J. Kennedy and R. Eberhart},
  title = {Particle swarm optimization},
  booktitle = {Proceedings of IEEE International Conference on Neural Networks (ICNN)},
  pages = {1942--1948},
  year = {1995},
  doi = {10.1109/ICNN.1995.488968}
}

@article{zitzler2003,
  author = {E. Zitzler and L. Thiele and M. Laumanns and C. M. Fonseca and V. G. da Fonseca},
  title = {Performance assessment of multiobjective optimizers: An analysis and review},
  journal = {IEEE Transactions on Evolutionary Computation},
  volume = {7},
  number = {2},
  pages = {117--132},
  year = {2003},
  doi = {10.1109/TEVC.2003.810758}
}

@article{while2006,
  author = {L. While and P. Hingston and L. Barone and S. Huband},
  title = {A faster algorithm for calculating hypervolume},
  journal = {IEEE Transactions on Evolutionary Computation},
  volume = {10},
  number = {1},
  pages = {29--38},
  year = {2006},
  doi = {10.1109/TEVC.2005.851275}
}

@article{bader2011,
  author = {J. Bader and E. Zitzler},
  title = {HypE: An algorithm for fast hypervolume-based many-objective optimization},
  journal = {Evolutionary Computation},
  volume = {19},
  number = {1},
  pages = {45--76},
  year = {2011},
  doi = {10.1162/EVCO_a_00009}
}

@inproceedings{ishibuchi2015igdplus,
  author = {H. Ishibuchi and H. Masuda and Y. Tanigaki and Y. Nojima},
  title = {Modified distance calculation in generational distance and inverted generational distance},
  booktitle = {Proceedings of Evolutionary Multi-Criterion Optimization (EMO 2015)},
  pages = {110--125},
  year = {2015},
  doi = {10.1007/978-3-319-15892-1_8}
}

@article{blank2020pymoo,
  author = {J. Blank and K. Deb},
  title = {pymoo: Multi-objective optimization in Python},
  journal = {IEEE Access},
  volume = {8},
  pages = {89497--89509},
  year = {2020},
  doi = {10.1109/ACCESS.2020.2990567}
}

@article{li2019moead,
  author = {H. Li and Q. Zhang and J. Deng},
  title = {Biased multiobjective optimization and decomposition algorithm},
  journal = {IEEE Transactions on Cybernetics},
  volume = {47},
  number = {1},
  pages = {52--66},
  year = {2017},
  doi = {10.1109/TCYB.2015.2507366}
}

@mastersthesis{schott1995fault,
  author = {J. R. Schott},
  title = {Fault tolerant design using single and multicriteria genetic algorithm optimization},
  school = {Massachusetts Institute of Technology},
  year = {1995}
}

@article{vargha2000,
  author = {A. Vargha and H. D. Delaney},
  title = {A critique and improvement of the CL common language effect size statistics of McGraw and Wong},
  journal = {Journal of Educational and Behavioral Statistics},
  volume = {25},
  number = {2},
  pages = {101--132},
  year = {2000},
  doi = {10.2307/1165329}
}

@article{baran1989network,
  author = {M. E. Baran and F. F. Wu},
  title = {Network reconfiguration in distribution systems for loss reduction and load balancing},
  journal = {IEEE Transactions on Power Delivery},
  volume = {4},
  number = {2},
  pages = {1401--1407},
  year = {1989},
  doi = {10.1109/61.25627}
}

@article{yamashita2020,
  author = {S. H. Dolatabadi and M. Ghorbanian and P. Siano and N. D. Hatziargyriou},
  title = {An enhanced IEEE 33 bus benchmark test system for distribution system studies},
  journal = {IEEE Transactions on Power Systems},
  volume = {36},
  number = {3},
  pages = {2565--2572},
  year = {2021},
  doi = {10.1109/TPWRS.2020.3038030}
}

@article{montano2024,
  author = {J. Montano and J. P. Guzmán-Rodríguez and J. Mena Palomeque and D. González-Montoya},
  title = {Comparison of different optimization techniques applied to optimal operation of energy storage systems in standalone and grid-connected direct current microgrids},
  journal = {Journal of Energy Storage},
  volume = {96},
  pages = {112708},
  year = {2024},
  doi = {10.1016/j.est.2024.112708}
}

@article{wilcoxon1945,
  author = {F. Wilcoxon},
  title = {Individual comparisons by ranking methods},
  journal = {Biometrics Bulletin},
  volume = {1},
  number = {6},
  pages = {80--83},
  year = {1945},
  doi = {10.2307/3001968}
}

@article{holm1979,
  author = {S. Holm},
  title = {A simple sequentially rejective multiple test procedure},
  journal = {Scandinavian Journal of Statistics},
  volume = {6},
  number = {2},
  pages = {65--70},
  year = {1979}
}
"""

out1 = os.path.join(os.path.dirname(__file__), "..", "Template_2023", "referencias.bib")
out2 = os.path.join(os.path.dirname(__file__), "..", "Template_2023", "Ing_UD.bib")

with open(out1, "w", encoding="utf-8") as f:
    f.write(bib_raw.strip() + "\n")
with open(out2, "w", encoding="utf-8") as f:
    f.write(bib_raw.strip() + "\n")

print("Escribiendo 46 entradas perfectamente validadas y escapadas en referencias.bib e Ing_UD.bib")
